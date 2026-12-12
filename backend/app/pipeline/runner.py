"""The ten-stage pipeline (blueprint §5). Each stage records a timing and emits a progress event."""

from __future__ import annotations

import time

from app.core.config import get_settings
from app.core.logging import analysis_id_var, log
from app.db.session import execute, fetch_one, tx
from app.pipeline import deterministic
from app.pipeline.elements import elements
from app.pipeline.events import emit
from app.pipeline.imaging import encode, open_rgb
from app.pipeline.persist import prepare_chunks, write_chunks, write_version
from app.pipeline.render import block_paths
from app.pipeline.validate import salvage, validate
from app.pipeline.verify import verify
from app.prompts import extraction_system, load_prompt
from app.providers.base import ProviderError, cost_usd, get_provider
from app.schemas.context import (
    ROUTER_LABELS,
    SCHEMA_VERSION,
    ContextDoc,
    load_doc,
    model_schema,
    router_schema,
)
from app.storage import get_storage

STAGE_NAMES = {
    "ingest": "Ingest",
    "sanitise": "Sanitise",
    "cache": "Cache",
    "route": "Route",
    "deterministic": "Palette",
    "extract": "Extract",
    "validate": "Validate",
    "verify": "Verify",
    "render": "Render",
    "persist": "Persist",
}


class RetryLater(Exception):
    """Provider busy (429/5xx/timeout after retries): the job goes back to the queue with run_after."""


class Run:
    def __init__(self, analysis_id: str):
        self.id = analysis_id
        self.stages: list[dict] = []
        self.input_tokens = 0
        self.output_tokens = 0
        self.started = time.perf_counter()

    async def stage(self, key: str, detail: str, ms: int) -> None:
        entry = {"stage": key, "name": STAGE_NAMES[key], "detail": detail, "ms": int(ms)}
        self.stages.append(entry)
        log.info("stage", extra={"stage": key, "ms": int(ms)})
        await self.emit("stage", entry)

    async def emit(self, event: str, data: dict) -> None:
        await emit(self.id, event, data)

    def tokens(self, result) -> None:
        self.input_tokens += result.input_tokens
        self.output_tokens += result.output_tokens


def cache_key(sha256: str, mode: str, model: str) -> str:
    s = get_settings()
    # An auto-mode result depends on the router prompt too.
    route = f"/{s.router_prompt_version}" if mode == "auto" else ""
    return f"{sha256}:{mode}{route}:{s.prompt_version}:{SCHEMA_VERSION}:{model}"


async def run_analysis(analysis_id: str) -> None:
    analysis_id_var.set(analysis_id)
    s = get_settings()
    provider = get_provider()
    async with tx() as conn:
        a = await fetch_one(
            conn,
            """
            select a.*, i.storage_path, i.sha256, i.phash, i.width, i.height, i.original_meta, i.original_filename
            from analyses a join images i on i.id = a.image_id where a.id = :id
            """,
            id=analysis_id,
        )
        if not a or a["status"] in ("succeeded", "partial", "failed"):
            return  # idempotent: a finished analysis is never run twice
        await execute(conn, "delete from job_events where analysis_id = :id", id=analysis_id)
        await execute(
            conn,
            "update analyses set status='running', stages='[]'::jsonb, error_code=null, error_message=null where id=:id",
            id=analysis_id,
        )
    await emit(analysis_id, "status", {"status": "running"})
    run = Run(analysis_id)
    owner = str(a["owner_id"])
    model = provider_model(provider)

    # 1-2: done at upload; report what happened there
    meta = a["original_meta"] or {}
    await run.stage(
        "ingest",
        f"{meta.get('format', 'image')} · {meta.get('bytes', 0) / 1e6:.1f} MB",
        meta.get("ingest_ms", 0),
    )
    await run.stage(
        "sanitise",
        f"{'EXIF stripped' if meta.get('had_exif') else 'no metadata'} · {a['width']}×{a['height']}",
        meta.get("sanitise_ms", 0),
    )
    data = await get_storage().get(a["storage_path"])
    img = open_rgb(data)

    # 3: cache check
    t = time.perf_counter()
    key = cache_key(a["sha256"], a["mode_requested"], model)
    async with tx() as conn:
        hit = await fetch_one(
            conn,
            """
            select a.id, a.mode_detected, a.route_confidence, a.model, v.json_content, v.overrides
            from analyses a join context_versions v on v.id = a.current_version_id
            where a.owner_id = :o and a.cache_key = :k and a.status = 'succeeded' and a.id <> :id
            order by a.created_at desc limit 1
            """,
            o=owner,
            k=key,
            id=analysis_id,
        )
        await execute(conn, "update analyses set cache_key = :k where id = :id", k=key, id=analysis_id)
    if hit:
        await run.stage("cache", "hit · reused an earlier analysis", (time.perf_counter() - t) * 1000)
        await finish_from_cache(run, a, hit)
        return
    await run.stage("cache", "miss", (time.perf_counter() - t) * 1000)

    try:
        # 4: route
        t = time.perf_counter()
        mode = a["mode_requested"]
        route_conf = 1.0
        if mode == "auto":
            small = img.copy()
            small.thumbnail((s.router_long_edge, s.router_long_edge))
            res = await provider.classify(
                encode(small, "PNG"),
                ROUTER_LABELS,
                system=load_prompt("router", s.router_prompt_version),
                schema=router_schema(),
            )
            run.tokens(res)
            parsed = res.parsed or {}
            guess = parsed.get("type") if parsed.get("type") in ROUTER_LABELS else "general"
            route_conf = float(parsed.get("confidence") or 0)
            if route_conf < s.route_threshold:
                detail = f"general · {guess} at {route_conf:.2f} is below {s.route_threshold}"
                mode = "general"
            else:
                mode, detail = guess, f"{guess} · {route_conf:.2f}"
        else:
            detail = f"skipped · {mode} chosen"
        async with tx() as conn:
            await execute(
                conn,
                "update analyses set mode_detected=:m, route_confidence=:c where id=:id",
                m=mode,
                c=route_conf,
                id=analysis_id,
            )
        await run.stage("route", detail, (time.perf_counter() - t) * 1000)

        # 5: deterministic facts
        t = time.perf_counter()
        pal = deterministic.palette(img)
        facts = deterministic.image_facts(img, meta)
        await run.stage("deterministic", f"{len(pal)} colours · k-means", (time.perf_counter() - t) * 1000)

        # 6-7: extract + validate, with one repair retry and one escalation
        doc, attempts, first_valid, extract_ms, validate_ms, repairs = await extract_and_validate(
            run, provider, data, mode, facts, pal, a["custom_instructions"]
        )
        status = "succeeded" if doc is not None else "partial"
        if doc is None:
            doc = run.salvaged  # type: ignore[attr-defined]
        if doc is None:
            raise PipelineFailed("SCHEMA_INVALID", "The model output could not be validated, even partly.")
        await run.stage("extract", f"{len(elements(doc))} elements", extract_ms)
        await run.stage(
            "validate",
            "ok · 0 repairs"
            if first_valid
            else (
                f"ok after {repairs} repair{'s' if repairs > 1 else ''}"
                if status == "succeeded"
                else "partial · kept what validated"
            ),
            validate_ms,
        )
        for el in elements(doc):
            await emit(analysis_id, "element", el)

        # 8: verify
        t = time.perf_counter()
        stats = await verify(doc, img, provider, {"source_sha256": a["sha256"], "source_phash": a["phash"]})
        run.input_tokens += stats.input_tokens
        run.output_tokens += stats.output_tokens
        vdetail = (
            "nothing below threshold"
            if not stats.checked
            else f"{stats.checked} region{'s' if stats.checked > 1 else ''} re-read · {stats.agreed} confirmed · {stats.flagged} flagged"
        )
        await run.stage("verify", vdetail, (time.perf_counter() - t) * 1000)

        # 9: merge code-owned facts + render
        t = time.perf_counter()
        doc = ContextDoc.model_validate({**doc.model_dump(), "palette": pal, "image_meta": facts})
        await run.stage("render", f"{len(block_paths(doc))} blocks", (time.perf_counter() - t) * 1000)

        # 10: persist
        t = time.perf_counter()
        items = await prepare_chunks(doc, {})
        async with tx() as conn:
            _, version_no = await write_version(
                conn,
                analysis_id=analysis_id,
                owner_id=owner,
                doc=doc,
                overrides={},
                source="model",
                edited_paths=[],
                model=run.model_used or model,  # type: ignore[attr-defined]
            )
            n = await write_chunks(
                conn,
                analysis_id=analysis_id,
                owner_id=owner,
                project_id=str(a["project_id"]) if a["project_id"] else None,
                mode=mode,
                items=items,
            )
        await run.stage("persist", f"v{version_no} · {n} chunks", (time.perf_counter() - t) * 1000)
        await complete(
            run,
            a,
            status=status,
            attempts=attempts,
            first_valid=first_valid,
            model=run.model_used or model,  # type: ignore[attr-defined]
            error=("SCHEMA_INVALID", "Some sections did not pass validation and were left out.")
            if status == "partial"
            else None,
        )
        await emit(analysis_id, "done", {"status": status, "version": version_no})
    except ProviderError as exc:
        if exc.retryable:
            await emit(
                analysis_id,
                "stage",
                {"stage": "retry", "name": "Queue", "detail": "provider busy · retrying", "ms": 0},
            )
            raise RetryLater(str(exc)) from exc
        await fail(
            run,
            a,
            exc.code or "PROVIDER_ERROR",
            exc.user_message or "The vision provider rejected the request.",
            retryable=exc.code == "PROVIDER_QUOTA",  # fine to retry once the quota resets
        )
    except PipelineFailed as exc:
        await fail(run, a, exc.code, exc.message, retryable=True)


class PipelineFailed(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


def provider_model(provider) -> str:
    if provider.name == "gemini":
        return get_settings().vision_model
    return getattr(provider, "model_id", "fake-recorded")


async def extract_and_validate(
    run: Run, provider, data: bytes, mode: str, facts: dict, pal: list[dict], custom: str | None
):
    s = get_settings()
    schema = model_schema(mode)
    system = extraction_system(mode, s.prompt_version, custom)
    known = {
        "mode": mode,
        "image": {k: facts[k] for k in ("width", "height", "aspect", "background")},
        "palette": pal,
    }
    plan: list[tuple[str | None, bool]] = [(None, False), (None, True)]
    if s.escalation_model and provider.name == "gemini":
        plan.append((s.escalation_model, True))
    errors: list[str] = []
    extract_ms = validate_ms = 0
    last_raw = None
    run.salvaged = None  # type: ignore[attr-defined]
    run.model_used = None  # type: ignore[attr-defined]
    run.first_errors = []  # type: ignore[attr-defined]
    for attempt, (model, repair) in enumerate(plan, start=1):
        sys_prompt = system
        if repair and errors:
            sys_prompt += (
                "\n\nYour previous output failed validation. Fix exactly these problems:\n- "
                + "\n- ".join(errors[:12])
            )
        t = time.perf_counter()
        res = await provider.extract(data, sys_prompt, schema, known, model=model)
        extract_ms += int((time.perf_counter() - t) * 1000)
        run.tokens(res)
        run.model_used = res.model  # type: ignore[attr-defined]
        t = time.perf_counter()
        doc, errors = validate(res.parsed, mode)
        validate_ms += int((time.perf_counter() - t) * 1000)
        if attempt == 1:
            run.first_errors = errors[:12]  # type: ignore[attr-defined]
        last_raw = res.parsed if res.parsed is not None else last_raw
        if doc is not None:
            return doc, attempt, attempt == 1, extract_ms, validate_ms, attempt - 1
        log.info("validation failed", extra={"attempt": attempt, "code": len(errors)})
        if attempt < len(plan):
            await run.emit(
                "stage",
                {
                    "stage": "validate",
                    "name": "Validate",
                    "detail": f"{len(errors)} problems · retrying with errors",
                    "ms": validate_ms,
                },
            )
    run.salvaged = salvage(last_raw, mode)  # type: ignore[attr-defined]
    return None, len(plan), False, extract_ms, validate_ms, len(plan) - 1


async def complete(
    run: Run, a: dict, *, status: str, attempts: int, first_valid: bool, model: str, error: tuple | None
) -> None:
    import json

    cost = cost_usd(run.input_tokens, run.output_tokens)
    latency = int((time.perf_counter() - run.started) * 1000) + sum(
        int((a["original_meta"] or {}).get(k, 0)) for k in ("ingest_ms", "sanitise_ms")
    )
    async with tx() as conn:
        await execute(
            conn,
            """
            update analyses set status=:st, model=:m, input_tokens=:it, output_tokens=:ot, cost_usd=:c, latency_ms=:l,
                   attempts=:at, first_pass_valid=:fv, stages=cast(:stages as jsonb), finished_at=now(),
                   error_code=:ec, error_message=:em
            where id=:id
            """,
            st=status,
            m=model,
            it=run.input_tokens,
            ot=run.output_tokens,
            c=cost,
            l=latency,
            at=attempts,
            fv=first_valid,
            stages=json.dumps(run.stages),
            ec=error[0] if error else None,
            em=error[1] if error else None,
            id=run.id,
        )
        await execute(
            conn,
            "update usage_events set input_tokens=:it, output_tokens=:ot, cost_usd=:c where analysis_id=:id and kind='analysis'",
            it=run.input_tokens,
            ot=run.output_tokens,
            c=cost,
            id=run.id,
        )
    log.info(
        "analysis finished",
        extra={
            "status": status,
            "ms": latency,
            "tokens": run.input_tokens + run.output_tokens,
            "model": model,
        },
    )


async def finish_from_cache(run: Run, a: dict, hit: dict) -> None:
    doc = load_doc(hit["json_content"])
    owner = str(a["owner_id"])
    items = await prepare_chunks(doc, {})
    async with tx() as conn:
        await execute(
            conn,
            "update analyses set mode_detected=:m, route_confidence=:c, cached_from=:src where id=:id",
            m=hit["mode_detected"],
            c=hit["route_confidence"],
            src=hit["id"],
            id=run.id,
        )
        _, version_no = await write_version(
            conn,
            analysis_id=run.id,
            owner_id=owner,
            doc=doc,
            overrides={},
            source="model",
            edited_paths=[],
            model=hit["model"],
            note="reused from cache",
        )
        await write_chunks(
            conn,
            analysis_id=run.id,
            owner_id=owner,
            project_id=str(a["project_id"]) if a["project_id"] else None,
            mode=doc.payload.mode,
            items=items,
        )
        # a cache hit made no model call: it does not count against the quota
        await execute(
            conn, "update usage_events set refunded=true where analysis_id=:id and kind='analysis'", id=run.id
        )
    for el in elements(doc):
        await emit(run.id, "element", el)
    await complete(run, a, status="succeeded", attempts=0, first_valid=True, model=hit["model"], error=None)
    await emit(run.id, "done", {"status": "succeeded", "version": version_no, "cached": True})


async def fail(run: Run, a: dict, code: str, message: str, *, retryable: bool) -> None:
    import json

    async with tx() as conn:
        await execute(
            conn,
            """
            update analyses set status='failed', error_code=:c, error_message=:m, finished_at=now(),
                   stages=cast(:stages as jsonb), input_tokens=:it, output_tokens=:ot, latency_ms=:l
            where id=:id
            """,
            c=code,
            m=message,
            stages=json.dumps(run.stages),
            it=run.input_tokens,
            ot=run.output_tokens,
            l=int((time.perf_counter() - run.started) * 1000),
            id=run.id,
        )
        # failed runs give the quota back
        await execute(
            conn, "update usage_events set refunded=true where analysis_id=:id and kind='analysis'", id=run.id
        )
    log.warning("analysis failed", extra={"code": code})
    await emit(run.id, "error", {"code": code, "message": message, "retryable": retryable})
    await emit(run.id, "done", {"status": "failed"})


async def fail_by_id(analysis_id: str, code: str, message: str) -> None:
    """Used by the queue when a job exhausts its attempts."""
    async with tx() as conn:
        a = await fetch_one(
            conn,
            "select a.*, i.original_meta from analyses a join images i on i.id=a.image_id where a.id=:id",
            id=analysis_id,
        )
    if a and a["status"] not in ("succeeded", "partial", "failed"):
        run = Run(analysis_id)
        await fail(run, a, code, message, retryable=True)
