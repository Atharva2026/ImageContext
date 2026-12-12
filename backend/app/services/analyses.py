"""Analyses: create, read (the view the SPA renders), and the editing model (blueprint §9)."""

from __future__ import annotations

import base64
import copy
import json
from datetime import UTC, datetime

from app.core.config import get_settings
from app.core.errors import AppError, NotFound
from app.db.session import execute, fetch_all, fetch_one, tx
from app.pipeline.elements import elements
from app.pipeline.persist import prepare_chunks, write_chunks, write_version
from app.pipeline.render import REGEN_PATH, render_block, render_blocks
from app.pipeline.validate import semantic_errors
from app.prompts import load_prompt
from app.providers.base import ProviderError, cost_usd, get_provider
from app.schemas.context import SCHEMA_VERSION, ContextDoc, load_doc, section_schema
from app.services import usage
from app.storage import get_storage
from app.worker import queue

MODES = ("auto", "ui", "diagram", "document", "chart", "general")


async def _analysis(conn, owner: str, analysis_id: str) -> dict:
    try:
        row = await fetch_one(
            conn,
            """
            select a.*, i.storage_path, i.original_filename, i.width, i.height, i.sha256, i.phash, i.exif_stripped,
                   i.id as img_id
            from analyses a join images i on i.id = a.image_id
            where a.id = cast(:id as uuid) and a.owner_id = :o
            """,
            id=analysis_id,
            o=owner,
        )
    except Exception:  # noqa: BLE001 — malformed uuid
        row = None
    if not row:
        raise NotFound("Analysis")
    return row


async def _current(conn, a: dict) -> dict | None:
    if not a["current_version_id"]:
        return None
    return await fetch_one(conn, "select * from context_versions where id = :v", v=a["current_version_id"])


# ── create ───────────────────────────────────────────────────────────────────────────────────────


async def create(
    owner: str,
    image_id: str,
    mode: str,
    custom: str | None,
    project_id: str | None,
    *,
    batch_id: str | None = None,
    batch_index: int | None = None,
) -> dict:
    if mode not in MODES:
        raise AppError("INVALID_MODE", f"mode must be one of {', '.join(MODES)}.", 422)
    s = get_settings()
    async with tx() as conn:
        img = await fetch_one(
            conn,
            "select id, project_id from images where id = cast(:id as uuid) and owner_id = :o",
            id=image_id,
            o=owner,
        )
        if not img:
            raise NotFound("Image")
        await usage.check_quota(conn, owner)
        n = await fetch_one(conn, "select count(*) + 1 as n from analyses where owner_id = :o", o=owner)
        row = await fetch_one(
            conn,
            """
            insert into analyses (owner_id, image_id, project_id, specimen_no, mode_requested, prompt_version,
                                  schema_version, custom_instructions, batch_id, batch_index)
            values (:o, :img, :p, :n, :m, :pv, :sv, :ci, cast(:b as uuid), :bi) returning id, status
            """,
            o=owner,
            img=img["id"],
            p=project_id or img["project_id"],
            n=n["n"] if n else 1,
            m=mode,
            pv=s.prompt_version,
            sv=SCHEMA_VERSION,
            ci=(custom or "").strip()[:500] or None,
            b=batch_id,
            bi=batch_index,
        )
        assert row
        await execute(
            conn,
            "insert into usage_events (owner_id, analysis_id, kind) values (:o, :a, 'analysis')",
            o=owner,
            a=row["id"],
        )
        await queue.enqueue(conn, str(row["id"]))
    queue.wake()
    aid = str(row["id"])
    return {"analysis_id": aid, "status": "queued", "events_url": f"/api/v1/analyses/{aid}/events"}


async def retry(owner: str, analysis_id: str) -> dict:
    async with tx() as conn:
        a = await _analysis(conn, owner, analysis_id)
        if a["status"] != "failed":
            raise AppError("NOT_RETRYABLE", "Only failed analyses can be retried.", 409)
        await usage.check_quota(conn, owner)
        await execute(
            conn,
            "update analyses set status='queued', error_code=null, error_message=null, finished_at=null where id=:id",
            id=a["id"],
        )
        await execute(
            conn,
            "insert into usage_events (owner_id, analysis_id, kind) values (:o, :a, 'analysis')",
            o=owner,
            a=a["id"],
        )
        await queue.enqueue(conn, str(a["id"]))
    queue.wake()
    return {
        "analysis_id": analysis_id,
        "status": "queued",
        "events_url": f"/api/v1/analyses/{analysis_id}/events",
    }


async def delete(owner: str, analysis_id: str) -> None:
    async with tx() as conn:
        a = await _analysis(conn, owner, analysis_id)
        await execute(conn, "delete from analyses where id = :id", id=a["id"])


# ── read ─────────────────────────────────────────────────────────────────────────────────────────


def _iso(dt: datetime | None) -> str | None:
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z") if dt else None


async def view(owner: str, analysis_id: str) -> dict:
    async with tx() as conn:
        a = await _analysis(conn, owner, analysis_id)
        v = await _current(conn, a)
        edits = await fetch_one(
            conn,
            "select count(*) filter (where source <> 'model') as n from context_versions where analysis_id = :a",
            a=a["id"],
        )
        chat = await fetch_all(
            conn,
            "select id, role, content, cited_ids from chat_messages where analysis_id = :a and role <> 'summary' order by created_at",
            a=a["id"],
        )
        stages = a["stages"] or []
        if a["status"] in ("queued", "running"):
            ev = await fetch_all(
                conn,
                "select data from job_events where analysis_id=:a and event='stage' order by id",
                a=a["id"],
            )
            stages = [e["data"] for e in ev]
        batch = None
        if a.get("batch_id"):
            sib = await fetch_all(
                conn,
                """select a.id, b.label from analyses a join batches b on b.id = a.batch_id
                   where a.batch_id = :b and a.owner_id = :o order by a.batch_index""",
                b=a["batch_id"],
                o=owner,
            )
            ids = [str(r["id"]) for r in sib]
            i = ids.index(str(a["id"]))
            batch = {
                "id": str(a["batch_id"]),
                "label": sib[0]["label"],
                "index": i,
                "total": len(ids),
                "prevId": ids[i - 1] if i > 0 else None,
                "nextId": ids[i + 1] if i + 1 < len(ids) else None,
            }
    url = await get_storage().signed_url(a["storage_path"])
    doc = load_doc(v["json_content"]) if v else None
    overrides = (v["overrides"] if v else {}) or {}
    mode = a["mode_detected"] or a["mode_requested"]
    out = {
        "id": str(a["id"]),
        "imageId": str(a["img_id"]),
        "status": a["status"],
        "mode": mode,
        "modeRequested": a["mode_requested"],
        "routeConfidence": round(a["route_confidence"], 3) if a["route_confidence"] is not None else 0,
        "title": doc.title if doc else f"{a['original_filename']}",
        "imageType": doc.image_type if doc else None,
        "summary": doc.summary if doc else "",
        "elements": [
            {k: e[k] for k in ("id", "kind", "label", "layer", "box_2d", "confidence", "verified")}
            for e in elements(doc)
        ]
        if doc
        else [],
        "palette": [p.model_dump() for p in doc.palette] if doc else [],
        "tables": [
            {
                "id": t.id,
                "caption": t.caption,
                "hasHeader": t.has_header,
                "rows": t.rows,
                "confidence": t.confidence,
            }
            for t in doc.tables
        ]
        if doc
        else [],
        "stages": [
            {"name": st.get("name", st.get("stage")), "detail": st.get("detail", ""), "ms": st.get("ms", 0)}
            for st in stages
        ],
        "model": a["model"]
        or (get_settings().vision_model if get_provider().name == "gemini" else "fake-recorded"),
        "promptVersion": f"{mode}/{a['prompt_version']}",
        "tokens": int(a["input_tokens"] + a["output_tokens"]),
        "inputTokens": int(a["input_tokens"]),
        "outputTokens": int(a["output_tokens"]),
        "costUsd": float(a["cost_usd"]),
        "latencyMs": int(a["latency_ms"]),
        "attempts": int(a["attempts"]),
        "specimenNo": int(a["specimen_no"]),
        "createdAt": _iso(a["created_at"]),
        "finishedAt": _iso(a["finished_at"]),
        "projectId": str(a["project_id"]) if a["project_id"] else None,
        "batch": batch,
        "image": {
            "url": url,
            "filename": a["original_filename"],
            "width": a["width"],
            "height": a["height"],
            "sha256": a["sha256"],
            "exifStripped": a["exif_stripped"],
        },
        "version": v["version_no"] if v else 0,
        "edits": int(edits["n"]) if edits else 0,
        "schemaVersion": a["schema_version"],
        "tags": doc.tags if doc else [],
        "uncertain": [
            {
                "refId": u.ref_id,
                "firstReading": u.first_reading or _label_for(doc, u.ref_id),
                "reRead": u.re_read or "",
                "note": u.note,
                **({"resolution": u.resolution} if u.resolution else {}),
            }
            for u in doc.uncertain
        ]
        if doc
        else [],
        "overrides": overrides,
        "blocks": render_blocks(doc, overrides) if doc else [],
        "chat": [
            {
                "id": str(m["id"]),
                "role": m["role"],
                "content": m["content"],
                "citedIds": list(m["cited_ids"] or []),
            }
            for m in chat
        ],
        "cachedFrom": str(a["cached_from"]) if a["cached_from"] else None,
        "customInstructions": a["custom_instructions"],
    }
    if a["error_code"]:
        out["error"] = {
            "code": a["error_code"],
            "message": a["error_message"] or "",
            "retryable": a["status"] == "failed" and a["error_code"] != "PROVIDER_ERROR",
        }
    return out


def _label_for(doc: ContextDoc | None, ref: str | None) -> str:
    if not doc or not ref:
        return ""
    return next((e["label"] for e in elements(doc) if e["id"] == ref), "")


def _cursor(created_at: datetime, id_: str) -> str:
    return base64.urlsafe_b64encode(f"{created_at.isoformat()}|{id_}".encode()).decode()


async def list_(
    owner: str, *, project_id: str | None, mode: str | None, cursor: str | None, limit: int
) -> dict:
    where = "a.owner_id = :o"
    params: dict = {"o": owner, "lim": limit + 1}
    if project_id:
        where += " and a.project_id = cast(:p as uuid)"
        params["p"] = project_id
    if mode:
        where += " and coalesce(a.mode_detected, a.mode_requested) = :m"
        params["m"] = mode
    if cursor:
        try:
            ts, cid = base64.urlsafe_b64decode(cursor.encode()).decode().split("|")
            where += " and (a.created_at, a.id) < (cast(:cts as timestamptz), cast(:cid as uuid))"
            params.update(cts=ts, cid=cid)
        except Exception:  # noqa: BLE001
            raise AppError("INVALID_CURSOR", "Invalid cursor.", 422) from None
    async with tx() as conn:
        rows = await fetch_all(
            conn,
            f"""
            select a.id, a.status, a.mode_requested, a.mode_detected, a.created_at, a.project_id, a.specimen_no,
                   i.storage_path, i.original_filename, i.width, i.height, i.sha256, i.exif_stripped,
                   v.json_content
            from analyses a join images i on i.id = a.image_id
            left join context_versions v on v.id = a.current_version_id
            where {where}
            order by a.created_at desc, a.id desc limit :lim
            """,
            **params,
        )
    items = []
    storage = get_storage()
    for r in rows[:limit]:
        doc = load_doc(r["json_content"]) if r["json_content"] else None
        items.append(
            {
                "id": str(r["id"]),
                "title": doc.title if doc else r["original_filename"],
                "mode": r["mode_detected"] or r["mode_requested"],
                "status": r["status"],
                "createdAt": _iso(r["created_at"]),
                "projectId": str(r["project_id"]) if r["project_id"] else None,
                "specimenNo": r["specimen_no"],
                "image": {
                    "url": await storage.signed_url(r["storage_path"]),
                    "filename": r["original_filename"],
                    "width": r["width"],
                    "height": r["height"],
                    "sha256": r["sha256"],
                    "exifStripped": r["exif_stripped"],
                },
                "elements": [
                    {k: e[k] for k in ("id", "kind", "label", "layer", "box_2d", "confidence", "verified")}
                    for e in elements(doc)
                ]
                if doc
                else [],
            }
        )
    next_cursor = (
        _cursor(rows[limit - 1]["created_at"], str(rows[limit - 1]["id"])) if len(rows) > limit else None
    )
    return {"items": items, "nextCursor": next_cursor}


# ── versions ─────────────────────────────────────────────────────────────────────────────────────


async def versions(owner: str, analysis_id: str) -> list[dict]:
    async with tx() as conn:
        a = await _analysis(conn, owner, analysis_id)
        rows = await fetch_all(
            conn,
            "select version_no, source, edited_paths, note, created_at from context_versions where analysis_id=:a order by version_no desc",
            a=a["id"],
        )
    return [
        {
            "version": r["version_no"],
            "source": r["source"],
            "editedPaths": list(r["edited_paths"] or []),
            "note": r["note"],
            "createdAt": _iso(r["created_at"]),
        }
        for r in rows
    ]


async def version(owner: str, analysis_id: str, n: int) -> dict:
    async with tx() as conn:
        a = await _analysis(conn, owner, analysis_id)
        r = await fetch_one(
            conn, "select * from context_versions where analysis_id=:a and version_no=:n", a=a["id"], n=n
        )
    if not r:
        raise NotFound("Version")
    return {
        "version": r["version_no"],
        "source": r["source"],
        "editedPaths": list(r["edited_paths"] or []),
        "json": r["json_content"],
        "markdown": r["markdown"],
        "overrides": r["overrides"],
        "createdAt": _iso(r["created_at"]),
    }


async def _new_version(
    a: dict,
    doc: ContextDoc,
    overrides: dict,
    *,
    source: str,
    edited: list[str],
    note: str,
    reindex: bool = True,
) -> int:
    owner = str(a["owner_id"])
    items = await prepare_chunks(doc, overrides) if reindex else None
    async with tx() as conn:
        _, n = await write_version(
            conn,
            analysis_id=str(a["id"]),
            owner_id=owner,
            doc=doc,
            overrides=overrides,
            source=source,
            edited_paths=edited,
            model=a["model"] or "unknown",
            note=note,
            created_at=a["created_at"],
        )
        if items is not None:
            await write_chunks(
                conn,
                analysis_id=str(a["id"]),
                owner_id=owner,
                project_id=str(a["project_id"]) if a["project_id"] else None,
                mode=doc.payload.mode,
                items=items,
            )
    return n


async def _load_current(owner: str, analysis_id: str) -> tuple[dict, ContextDoc, dict]:
    async with tx() as conn:
        a = await _analysis(conn, owner, analysis_id)
        v = await _current(conn, a)
    if not v:
        raise AppError("NOT_READY", "This analysis has no result yet.", 409)
    return a, load_doc(v["json_content"]), dict(v["overrides"] or {})


async def restore(owner: str, analysis_id: str, n: int) -> dict:
    old = await version(owner, analysis_id, n)
    a, _, _ = await _load_current(owner, analysis_id)
    doc = load_doc(old["json"])
    new = await _new_version(
        a,
        doc,
        dict(old["overrides"] or {}),
        source="user",
        edited=list(old["overrides"] or {}),
        note=f"restored v{n}",
    )
    return {"version": new}


# ── block editing (blueprint §9) ─────────────────────────────────────────────────────────────────

EDITABLE = {
    "summary",
    "elements",
    "text",
    "tables",
    "payload",
    "payload.explanation",
    "palette",
    "uncertain",
    "tags",
    "notes",
}


def _check_path(path: str, doc: ContextDoc) -> None:
    if (
        path not in EDITABLE
        or (path == "payload.explanation" and doc.payload.mode not in ("diagram", "chart"))
        or (path == "tables" and not doc.tables)
    ):
        raise AppError("UNKNOWN_BLOCK", f'There is no block "{path}".', 404)


async def edit_block(owner: str, analysis_id: str, path: str, content: str) -> dict:
    a, doc, overrides = await _load_current(owner, analysis_id)
    _check_path(path, doc)
    content = content.rstrip()
    if len(content) > 20_000:
        raise AppError("BLOCK_TOO_LONG", "A block can hold at most 20,000 characters.", 422)
    if content == render_block(doc, path):
        overrides.pop(path, None)
    else:
        overrides[path] = content
    n = await _new_version(a, doc, overrides, source="user", edited=[path], note=f"edited {path}")
    return {"version": n, "edited": path in overrides}


async def revert_block(owner: str, analysis_id: str, path: str) -> dict:
    a, doc, overrides = await _load_current(owner, analysis_id)
    _check_path(path, doc)
    if path not in overrides:
        return {"version": None, "edited": False}
    overrides.pop(path)
    n = await _new_version(a, doc, overrides, source="user", edited=[path], note=f"reverted {path}")
    return {"version": n, "edited": False}


def _set_path(doc: dict, path: str, value) -> None:
    head, _, rest = path.partition(".")
    if rest:
        doc[head][rest] = value
    else:
        doc[head] = value


def _get_path(doc: dict, path: str):
    head, _, rest = path.partition(".")
    return doc[head][rest] if rest else doc[head]


def _apply(doc: ContextDoc, json_path: str, value) -> ContextDoc:
    data = doc.model_dump()
    if json_path == "payload" and isinstance(value, dict):
        value = {**value, "mode": doc.payload.mode}
    _set_path(data, json_path, value)
    try:
        candidate = ContextDoc.model_validate(data)
    except Exception as exc:  # noqa: BLE001
        raise AppError(
            "REGENERATE_INVALID", f"The regenerated section did not validate: {exc}"[:300], 422
        ) from None
    errors = semantic_errors(candidate.model_dump())
    if errors:
        raise AppError("REGENERATE_INVALID", "The regenerated section did not validate: " + errors[0], 422)
    return candidate


async def regenerate_block(owner: str, analysis_id: str, path: str) -> dict:
    """Re-run one section with the image and the rest of the JSON as context. If the user edited the block,
    nothing is applied: the proposal comes back for a diff and the user picks (blueprint §9)."""
    s = get_settings()
    a, doc, overrides = await _load_current(owner, analysis_id)
    _check_path(path, doc)
    if path not in REGEN_PATH:
        raise AppError(
            "NOT_REGENERABLE",
            f'"{path}" is computed by code or written by you; it cannot be regenerated.',
            422,
        )
    if a["regen_count"] >= s.max_regenerate_per_analysis:
        raise AppError("REGENERATE_LIMIT", "This analysis has reached its regenerate limit.", 429)
    json_path = REGEN_PATH[path]
    data = doc.model_dump()
    current = _get_path(data, json_path)
    rest = copy.deepcopy(data)
    _set_path(rest, json_path, None)
    for k in ("palette", "image_meta"):
        rest.pop(k, None)
    image = await get_storage().get(a["storage_path"])
    provider = get_provider()
    system = load_prompt("shared", s.prompt_version) + "\n\n" + load_prompt("regenerate", "v1")
    try:
        res = await provider.extract(
            image,
            system,
            section_schema(doc.payload.mode, json_path),
            {
                "mode": doc.payload.mode,
                "section_path": json_path,
                "current_value": current,
                "rest_of_analysis": rest,
            },
        )
    except ProviderError as exc:
        raise AppError(
            "PROVIDER_ERROR", "The vision provider could not regenerate this block.", 502, exc.retryable
        ) from None
    async with tx() as conn:
        await execute(conn, "update analyses set regen_count = regen_count + 1 where id=:id", id=a["id"])
        await execute(
            conn,
            "insert into usage_events (owner_id, analysis_id, kind, input_tokens, output_tokens, cost_usd) values (:o,:a,'regenerate',:i,:t,:c)",
            o=owner,
            a=a["id"],
            i=res.input_tokens,
            t=res.output_tokens,
            c=cost_usd(res.input_tokens, res.output_tokens),
        )
    if not res.parsed or "value" not in res.parsed:
        raise AppError("REGENERATE_INVALID", "The regenerated section was not valid JSON.", 422)
    value = res.parsed["value"]
    candidate = _apply(doc, json_path, value)
    proposal = render_block(candidate, path)
    edited = path in overrides
    if edited:
        return {
            "path": path,
            "applied": False,
            "edited": True,
            "current": overrides[path],
            "proposal": proposal,
            "value": value,
            "version": None,
        }
    n = await _new_version(a, candidate, overrides, source="regen", edited=[path], note=f"regenerated {path}")
    return {
        "path": path,
        "applied": True,
        "edited": False,
        "current": proposal,
        "proposal": proposal,
        "value": value,
        "version": n,
    }


async def accept_regenerated(owner: str, analysis_id: str, path: str, value) -> dict:
    """User chose 'Use regenerated' in the diff: apply the JSON and drop their override."""
    a, doc, overrides = await _load_current(owner, analysis_id)
    _check_path(path, doc)
    if path not in REGEN_PATH:
        raise AppError("NOT_REGENERABLE", f'"{path}" cannot be regenerated.', 422)
    candidate = _apply(doc, REGEN_PATH[path], value)
    overrides.pop(path, None)
    n = await _new_version(
        a, candidate, overrides, source="regen", edited=[path], note=f"accepted regenerated {path}"
    )
    return {"version": n, "edited": False}


async def resolve_uncertain(owner: str, analysis_id: str, ref_id: str, resolution: str) -> dict:
    """'Needs your eye' card: accept the re-read, keep the first reading, or mark unreadable."""
    if resolution not in ("accepted", "kept", "unreadable"):
        raise AppError("INVALID_RESOLUTION", "resolution must be accepted, kept or unreadable.", 422)
    a, doc, overrides = await _load_current(owner, analysis_id)
    data = doc.model_dump()
    entry = next((u for u in data["uncertain"] if u["ref_id"] == ref_id), None)
    if not entry:
        raise NotFound("Uncertain item")
    entry["resolution"] = resolution
    for item in _items_with_id(data, ref_id):
        if resolution == "accepted" and entry.get("re_read"):
            for key in ("text", "label", "name"):
                if key in item:
                    item[key] = entry["re_read"]
                    break
            item["confidence"], item["verified"] = max(item["confidence"], 0.9), True
        elif resolution == "kept":
            item["verified"] = True
            item["confidence"] = max(item["confidence"], 0.6)
        elif resolution == "unreadable" and "text" in item:
            item["text"] = "UNREADABLE"
    new_doc = ContextDoc.model_validate(data)
    n = await _new_version(
        a, new_doc, overrides, source="user", edited=["uncertain"], note=f"{resolution} {ref_id}"
    )
    return {"version": n}


async def ask_region(owner: str, analysis_id: str, box: list[int], question: str | None) -> dict:
    """Crop the drawn box (with a little margin for context) and ask the model what it is."""
    from app.pipeline.imaging import crop_box, encode, open_rgb

    s = get_settings()
    a, doc, _ = await _load_current(owner, analysis_id)
    if a["region_count"] >= s.max_region_questions_per_analysis:
        raise AppError("REGION_LIMIT", "This analysis has reached its limit of region questions.", 429)
    image = await get_storage().get(a["storage_path"])
    crop = encode(crop_box(open_rgb(image), box, pad=0.12, min_side=256), "PNG")
    try:
        res = await get_provider().ask_region(
            crop,
            system=load_prompt("region", "v1"),
            question=(question or "").strip(),
            context={
                "box_2d": box,
                "summary": doc.summary,
                "source_sha256": a["sha256"],
                "source_phash": a["phash"],
            },
        )
    except ProviderError as exc:
        raise AppError(
            exc.code or "PROVIDER_ERROR",
            exc.user_message or "The vision provider could not read this region.",
            502,
            exc.retryable,
        ) from None
    async with tx() as conn:
        await execute(conn, "update analyses set region_count = region_count + 1 where id=:id", id=a["id"])
        await execute(
            conn,
            "insert into usage_events (owner_id, analysis_id, kind, input_tokens, output_tokens, cost_usd) values (:o,:a,'region',:i,:t,:c)",
            o=owner,
            a=a["id"],
            i=res.input_tokens,
            t=res.output_tokens,
            c=cost_usd(res.input_tokens, res.output_tokens),
        )
    p = res.parsed or {}
    if not isinstance(p.get("label"), str) or not isinstance(p.get("answer"), str):
        raise AppError("REGION_INVALID", "The model's answer about this region was not valid.", 502, True)
    text = (p.get("text") or "").strip()
    return {
        "box_2d": box,
        "label": p["label"].strip()[:200] or "Region",
        "kind": p.get("kind") if p.get("kind") in REGION_KINDS else "other",
        "text": None if not text or text == "UNREADABLE" else text,
        "unreadable": text == "UNREADABLE",
        "answer": p["answer"].strip(),
        "confidence": max(0.0, min(1.0, float(p.get("confidence") or 0))),
    }


REGION_KINDS = ("text", "button", "input", "icon", "image", "chart", "diagram", "other")
_TEXT_ROLE = {"button": "button", "text": "label"}
_UI_KIND = {
    "text": "text",
    "button": "button",
    "input": "input",
    "icon": "icon",
    "image": "image",
    "chart": "chart",
}


def _next_id(data: dict) -> str:
    found = [0]

    def walk(v) -> None:
        if isinstance(v, dict):
            if isinstance(v.get("id"), str) and v["id"].startswith("el_") and v["id"][3:].isdigit():
                found.append(int(v["id"][3:]))
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)

    walk(data)
    return f"el_{max(found) + 1}"


async def add_element(owner: str, analysis_id: str, el: dict) -> dict:
    """Add a region the user identified as a verified element (new version, re-indexed for search)."""
    a, doc, overrides = await _load_current(owner, analysis_id)
    data = doc.model_dump()
    new_id = _next_id(data)
    ev = {"id": new_id, "box_2d": el["box_2d"], "confidence": el["confidence"], "verified": True}
    mode, kind, text = doc.payload.mode, el["kind"], (el.get("text") or "").strip()
    if mode == "ui" and kind != "text":
        data["payload"]["components"].append(
            {**ev, "kind": _UI_KIND.get(kind, "other"), "label": el["label"], "parent_id": None}
        )
    elif mode == "diagram" and kind in ("diagram", "other", "image", "icon"):
        data["payload"]["entities"].append({**ev, "text": el["label"], "role": "label"})
    elif mode == "document" and kind in ("image", "chart", "diagram"):
        data["payload"]["figures"].append({**ev, "label": el["label"]})
    elif mode == "general" and kind not in ("text", "button"):
        data["payload"]["objects"].append({**ev, "label": el["label"]})
    else:
        data["text"].append({**ev, "text": text or el["label"], "role": _TEXT_ROLE.get(kind, "other")})
    new_doc = ContextDoc.model_validate(data)
    errs = semantic_errors(new_doc.model_dump())
    if errs:
        raise AppError("INVALID_ELEMENT", "; ".join(errs[:3]), 422)
    n = await _new_version(
        a, new_doc, overrides, source="user", edited=["elements"], note=f"added {new_id} from a region"
    )
    return {"version": n, "id": new_id}


def _items_with_id(data: dict, ref_id: str):
    for t in data.get("text", []):
        if t.get("id") == ref_id:
            yield t
    for value in (data.get("payload") or {}).values():
        if isinstance(value, list):
            for it in value:
                if isinstance(it, dict) and it.get("id") == ref_id:
                    yield it


def dumps(value) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2)
