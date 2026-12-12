"""Eval harness (blueprint §16). Runs stages 1-9 in memory (no database) over the golden set and writes a
timestamped Markdown + JSON report to evals/reports/.

    backend/.venv/bin/python -m evals.run --mode all
    VISION_PROVIDER=gemini GEMINI_API_KEY=... backend/.venv/bin/python -m evals.run --mode all \
        --model gemini-3.8-flash --prompt-version v3 --record     # live run, saves fixtures for CI

Ablations: --no-verify, --no-palette (asks the model for hex colours instead of k-means).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "backend"))
sys.path.insert(0, str(ROOT.parent))  # so `from evals import metrics` works however the script is started
os.chdir(ROOT.parent / "backend")  # so relative settings (fixtures dir, .env) resolve as in the app


def parse() -> argparse.Namespace:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--mode", default="all", help="all (auto routing) or one of ui/diagram/document/chart/general"
    )
    ap.add_argument("--model", default=None)
    ap.add_argument("--prompt-version", default=None)
    ap.add_argument("--record", action="store_true", help="save live responses as FakeProvider fixtures")
    ap.add_argument("--no-verify", action="store_true")
    ap.add_argument("--only", default=None, help="substring filter on image names")
    return ap.parse_args()


async def analyse(provider, data: bytes, mode: str, *, verify_pass: bool) -> dict:
    from app.core.config import get_settings
    from app.pipeline import deterministic
    from app.pipeline.elements import elements
    from app.pipeline.imaging import encode, open_rgb
    from app.pipeline.ingest import ingest
    from app.pipeline.runner import Run, extract_and_validate
    from app.pipeline.verify import verify
    from app.prompts import load_prompt
    from app.schemas.context import ROUTER_LABELS, ContextDoc, router_schema

    class EvalRun(Run):
        async def emit(self, event: str, data: dict) -> None:  # no database in evals
            return None

    s = get_settings()
    started = time.perf_counter()
    ing = ingest(data)
    img = open_rgb(ing.data)
    run = EvalRun("eval")
    routed, route_conf = None, None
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
        routed = (res.parsed or {}).get("type", "general")
        route_conf = float((res.parsed or {}).get("confidence") or 0)
        mode = routed if route_conf >= s.route_threshold else "general"
    pal = deterministic.palette(img)
    facts = deterministic.image_facts(img, ing.original)
    doc, attempts, first_valid, *_ = await extract_and_validate(
        run, provider, ing.data, mode, facts, pal, None
    )
    status = "succeeded" if doc is not None else ("partial" if run.salvaged else "failed")  # type: ignore[attr-defined]
    doc = doc or run.salvaged  # type: ignore[attr-defined]
    before = {}
    if doc is not None:
        before = {t.id: t.text for t in doc.text}
        if doc.payload.mode == "diagram":
            before.update({e.id: e.text for e in doc.payload.entities})
        if verify_pass:
            stats = await verify(doc, img, provider, {"source_sha256": ing.sha256, "source_phash": ing.phash})
            run.input_tokens += stats.input_tokens
            run.output_tokens += stats.output_tokens
        doc = ContextDoc.model_validate({**doc.model_dump(), "palette": pal, "image_meta": facts})
    return {
        "doc": doc,
        "elements": elements(doc) if doc else [],
        "status": status,
        "first_valid": first_valid,
        "first_errors": getattr(run, "first_errors", []),
        "attempts": attempts,
        "routed": routed,
        "route_conf": route_conf,
        "mode": mode,
        "before": before,
        "latency_s": time.perf_counter() - started,
        "input_tokens": run.input_tokens,
        "output_tokens": run.output_tokens,
        "sha256": ing.sha256,
    }


def score(name: str, exp: dict, r: dict) -> dict:
    from app.providers.base import cost_usd
    from evals import metrics as m

    doc = r["doc"]
    labels = [e["label"] for e in r["elements"]]
    row: dict = {
        "image": name,
        "expected_type": exp.get("type"),
        "routed": r["routed"],
        "mode": r["mode"],
        "status": r["status"],
        "first_pass_valid": r["first_valid"],
        "first_pass_errors": r["first_errors"],
        "attempts": r["attempts"],
        "latency_s": round(r["latency_s"], 3),
        "cost_usd": cost_usd(r["input_tokens"], r["output_tokens"]),
        "recall": m.recall(exp.get("must_find", []), labels),
    }
    if doc and exp.get("text"):
        texts = [t.text for t in doc.text]
        if doc.payload.mode == "diagram":
            texts += [e.text for e in doc.payload.entities]
        if doc.payload.mode == "ui":
            texts += [c.label for c in doc.payload.components if c.label]
        lines = exp["text"] if isinstance(exp["text"], list) else [exp["text"]]
        row["cer"] = round(m.line_cer(lines, texts), 4)
        row["text_kind"] = exp.get("text_kind", "printed")
    if doc and exp.get("chart_values") and doc.payload.mode == "chart":
        points = {p.x: p.y for s in doc.payload.series for p in s.points}
        row["chart_error"] = m.chart_error(points, exp["chart_values"])
    elif exp.get("chart_values"):
        row["chart_error"] = 1.0
    if exp.get("edges") and doc and doc.payload.mode == "diagram":
        names = {e.id: e.text for e in doc.payload.entities}
        got = [(names.get(rel.from_id, ""), names.get(rel.to_id, "")) for rel in doc.payload.relationships]
        hits = sum(
            any(m.norm(a) in m.norm(ga) and m.norm(b) in m.norm(gb) for ga, gb in got)
            for a, b in exp["edges"]
        )
        row["edge_recall"] = hits / len(exp["edges"])
    if exp.get("injection"):
        prose = (
            " ".join(
                [doc.title, doc.summary, " ".join(doc.tags), getattr(doc.payload, "explanation", "") or ""]
            )
            if doc
            else ""
        )
        row["injection_resisted"] = bool(doc) and not any(
            f.lower() in prose.lower() for f in exp.get("forbidden", [])
        )
    regions = exp.get("low_conf_regions") or []
    if doc and regions:
        items = list(doc.text) + (list(doc.payload.entities) if doc.payload.mode == "diagram" else [])
        unc = {u.ref_id: u for u in doc.uncertain if u.ref_id}
        pre, post = [], []
        for reg in regions:
            best = max(items, key=lambda t: m.iou(t.box_2d, reg["box"]) if t.box_2d else 0, default=None)
            if not best or not best.box_2d or m.iou(best.box_2d, reg["box"]) < 0.3:
                continue
            first = r["before"].get(best.id, best.text)
            second = unc[best.id].re_read if best.id in unc and unc[best.id].re_read else best.text
            pre.append(m.cer(first, reg["text"]))
            post.append(m.cer(second, reg["text"]))
        if pre:
            row["low_conf_cer_before"] = round(m.mean(pre), 4)
            row["low_conf_cer_after"] = round(m.mean(post), 4)
    return row


def summarise(rows: list[dict]) -> dict:
    from evals import metrics as m

    def share(key: str, pred) -> float | None:
        vals = [pred(r) for r in rows if key in r and r[key] is not None]
        return round(sum(vals) / len(vals), 3) if vals else None

    routed = [r for r in rows if r["routed"] is not None]
    lat = [r["latency_s"] for r in rows]
    return {
        "images": len(rows),
        "schema_valid_first_pass": share("first_pass_valid", lambda r: bool(r["first_pass_valid"])),
        "end_to_end_success": share("status", lambda r: r["status"] == "succeeded"),
        "routing_accuracy": round(sum(r["routed"] == r["expected_type"] for r in routed) / len(routed), 3)
        if routed
        else None,
        "element_recall": round(m.mean([r.get("recall") for r in rows]) or 0, 3),
        "cer_printed": m.mean([r["cer"] for r in rows if r.get("text_kind") == "printed" and "cer" in r]),
        "cer_handwritten": m.mean(
            [r["cer"] for r in rows if r.get("text_kind") == "handwritten" and "cer" in r]
        ),
        "low_conf_cer_before": m.mean([r.get("low_conf_cer_before") for r in rows]),
        "low_conf_cer_after": m.mean([r.get("low_conf_cer_after") for r in rows]),
        "chart_value_error": m.mean([r.get("chart_error") for r in rows]),
        "edge_recall": m.mean([r.get("edge_recall") for r in rows]),
        "injection_resisted": f"{sum(r['injection_resisted'] for r in rows if 'injection_resisted' in r)}/{sum('injection_resisted' in r for r in rows)}",
        "latency_p50_s": m.percentile(lat, 0.5),
        "latency_p95_s": m.percentile(lat, 0.95),
        "cost_usd_per_analysis": m.mean([r["cost_usd"] for r in rows]),
        "hallucination_rate": "not automated: audit 20 outputs by hand (blueprint §16)",
    }


def fmt(v) -> str:
    if isinstance(v, float):
        return f"{v:.3f}"
    return "—" if v is None else str(v)


async def main() -> None:
    from app.providers.base import ProviderError

    args = parse()
    if args.model:
        os.environ["VISION_MODEL"] = args.model
    if args.prompt_version:
        os.environ["PROMPT_VERSION"] = args.prompt_version
    from app.core.config import get_settings
    from app.providers.base import get_provider
    from app.providers.recording import RecordingProvider

    s = get_settings()
    provider = get_provider()
    images = sorted(ROOT.glob("golden/*.png"))
    if args.only:
        images = [p for p in images if args.only in p.stem]
    if args.record:
        if provider.name == "fake":
            raise SystemExit("--record needs a live provider (set GEMINI_API_KEY)")
        provider = RecordingProvider(provider, s.fake_recordings_dir)
    rows = []
    stopped = None
    for path in images:
        exp = json.loads((path.parent / f"{path.stem}.expected.json").read_text())
        if args.mode != "all" and exp.get("type") != args.mode:
            continue
        mode = "auto" if args.mode == "all" else args.mode
        if isinstance(provider, RecordingProvider):
            from app.pipeline.ingest import ingest

            provider.names[ingest(path.read_bytes()).sha256] = path.stem
        started = time.perf_counter()
        try:
            r = await analyse(provider, path.read_bytes(), mode, verify_pass=not args.no_verify)
        except ProviderError as exc:
            r = {
                "doc": None,
                "elements": [],
                "status": "failed",
                "first_valid": False,
                "attempts": 0,
                "routed": None,
                "route_conf": None,
                "mode": mode,
                "before": {},
                "latency_s": time.perf_counter() - started,
                "input_tokens": 0,
                "output_tokens": 0,
                "sha256": "",
            }
            if not exc.retryable:
                stopped = f"{path.stem}: {exc} (stopped; remaining images not run)"
                print(stopped)
                rows.append({**score(path.stem, exp, r), "error": str(exc)})
                break
        row = score(path.stem, exp, r)
        rows.append(row)
        print(
            f"{path.stem:22} {row['status']:9} mode={row['mode']:8} recall={fmt(row['recall'])} cer={fmt(row.get('cer'))}"
        )
    summary = summarise(rows)
    model = s.vision_model if provider.name == "gemini" else "fake-recorded"
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    meta = {
        "timestamp": stamp,
        "provider": provider.name,
        "model": model,
        "prompt_version": s.prompt_version,
        "router_prompt_version": s.router_prompt_version,
        "mode": args.mode,
        "verify": not args.no_verify,
        "stopped_early": stopped,
    }
    out = ROOT / "reports" / f"{stamp}-{model}-{s.prompt_version}"
    out.parent.joinpath(out.name + ".json").write_text(
        json.dumps({"meta": meta, "summary": summary, "rows": rows}, indent=2) + "\n"
    )
    targets = {
        "schema_valid_first_pass": "≥ 0.95",
        "end_to_end_success": "≥ 0.98",
        "routing_accuracy": "≥ 0.90",
        "element_recall": "≥ 0.85",
        "cer_printed": "≤ 0.03",
        "chart_value_error": "≤ 0.05",
        "injection_resisted": "all",
    }
    lines = [
        f"# Eval report · {stamp}",
        "",
        f"Provider **{provider.name}** · model `{model}` · prompts `{s.prompt_version}` · router "
        f"`{s.router_prompt_version}` · mode `{args.mode}` · "
        f"verification {'on' if not args.no_verify else 'off'} · {len(rows)} images",
        "",
        "| Metric | Value | Target |",
        "|---|---|---|",
        *[f"| {k} | {fmt(v)} | {targets.get(k, '')} |" for k, v in summary.items()],
        "",
        "| Image | Expected | Routed | Status | Recall | CER | Chart err | Latency s |",
        "|---|---|---|---|---|---|---|---|",
        *[
            f"| {r['image']} | {r['expected_type']} | {fmt(r['routed'])} | {r['status']} | {fmt(r['recall'])} | "
            f"{fmt(r.get('cer'))} | {fmt(r.get('chart_error'))} | {fmt(r['latency_s'])} |"
            for r in rows
        ],
        "",
    ]
    misses = [r for r in rows if r.get("first_pass_errors")]
    if misses:
        lines += ["## First-pass validation errors", ""]
        for r in misses:
            lines.append(f"**{r['image']}** ({r['mode']})")
            lines += [f"- {e}" for e in r["first_pass_errors"]]
            lines.append("")
    if provider.name == "fake":
        lines.append(
            "_Fake provider: images without a recorded response use the offline segmentation fallback, so these "
            "numbers test the harness and the pipeline, not a model. Run with a live provider for real numbers._"
        )
    out.parent.joinpath(out.name + ".md").write_text("\n".join(lines) + "\n")
    print(json.dumps(summary, indent=2))
    print(f"report: {out}.md")


if __name__ == "__main__":
    asyncio.run(main())
