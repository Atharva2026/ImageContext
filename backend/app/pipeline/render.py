"""Stage 9: render blocks, Markdown, the context pack and design tokens from JSON with templates.
No model calls here: detail levels and exports are free and instant (blueprint §8)."""

from __future__ import annotations

import json
import statistics
from datetime import datetime
from html import escape
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from app.core.config import get_settings
from app.pipeline.elements import elements
from app.providers.base import estimate_tokens
from app.schemas.context import ContextDoc

_env = Environment(
    loader=FileSystemLoader(Path(__file__).parent.parent / "templates"),
    autoescape=False,
    trim_blocks=False,
    lstrip_blocks=False,
    keep_trailing_newline=True,
    undefined=StrictUndefined,
)
_env.filters["cell"] = lambda v: str(v if v is not None else "").replace("|", "\\|").replace("\n", " ")
_env.filters["num"] = lambda v: (
    (f"{v:,.0f}" if abs(v) >= 100 else f"{v:g}") if isinstance(v, int | float) else v
)
_env.filters["x"] = lambda v: escape(str(v), quote=False)


def _ui_tree(payload) -> list[str]:
    """Indented component tree from parent_id links (regions are roots)."""
    nodes = {r.id: (r.name, "region") for r in payload.regions}
    nodes.update({c.id: (c.label or c.kind, c.kind) for c in payload.components})
    children: dict[str | None, list[str]] = {}
    for c in payload.components:
        parent = c.parent_id if c.parent_id in nodes else None
        children.setdefault(parent, []).append(c.id)
    for r in payload.regions:
        children.setdefault(None, []).insert(0, r.id)
    lines: list[str] = []

    def walk(node_id: str, depth: int) -> None:
        label, kind = nodes[node_id]
        lines.append(f"{'  ' * depth}- {kind}: {label} ({node_id})")
        for child in children.get(node_id, []):
            walk(child, depth + 1)

    seen = set()
    for root in children.get(None, []):
        if root not in seen:
            seen.add(root)
            walk(root, 0)
    return lines


_env.globals["ui_tree"] = _ui_tree
_env.globals["tree"] = None
_blocks = _env.get_template("markdown/blocks.j2").module

TITLES = {
    "summary": "Summary",
    "elements": "Key elements",
    "text": "Extracted text",
    "tables": "Tables",
    "payload": "Structure",
    "payload.explanation": "Explanation",
    "palette": "Colours",
    "uncertain": "Uncertain or unreadable",
    "tags": "Tags",
    "notes": "Notes",
}
# Blocks that map to a JSON path the model can regenerate (elements → payload, palette → code).
REGEN_PATH = {
    "summary": "summary",
    "elements": "payload",
    "text": "text",
    "tables": "tables",
    "payload": "payload",
    "payload.explanation": "payload.explanation",
    "uncertain": "uncertain",
    "tags": "tags",
}


def block_paths(doc: ContextDoc) -> list[str]:
    paths = ["summary", "elements", "text"] + (["tables"] if doc.tables else []) + ["payload"]
    if doc.payload.mode in ("diagram", "chart"):
        paths.append("payload.explanation")
    return paths + ["palette", "uncertain", "tags", "notes"]


def render_block(doc: ContextDoc, path: str) -> str:
    low = get_settings().verify_threshold
    names = {e["id"]: e["label"] for e in elements(doc)}
    match path:
        case "summary":
            out = _blocks.summary(doc)
        case "elements":
            out = _blocks.elements(elements(doc))
        case "text":
            out = _blocks.text(doc, low)
        case "tables":
            out = _blocks.tables(doc)
        case "payload":
            out = _blocks.payload(doc, names)
        case "payload.explanation":
            out = _blocks.explanation(doc)
        case "palette":
            out = _blocks.palette(doc)
        case "uncertain":
            out = _blocks.uncertain(doc)
        case "tags":
            out = _blocks.tags(doc)
        case "notes":
            out = ""
        case _:
            raise KeyError(path)
    return _tidy(str(out))


def _tidy(text: str) -> str:
    lines = [ln.rstrip() for ln in text.strip().splitlines()]
    out: list[str] = []
    for ln in lines:
        if ln == "" and out and out[-1] == "":
            continue
        out.append(ln)
    return "\n".join(out)


def render_blocks(doc: ContextDoc, overrides: dict[str, str]) -> list[dict]:
    blocks = []
    for path in block_paths(doc):
        generated = render_block(doc, path)
        override = overrides.get(path)
        blocks.append(
            {
                "path": path,
                "title": TITLES[path],
                "generated": generated,
                "content": override if override is not None else generated,
                "edited": override is not None and override != generated,
                "regenerable": path in REGEN_PATH,
            }
        )
    return blocks


def plain_title(title: str) -> str:
    return title.replace("{", "").replace("}", "")


def render_markdown(doc: ContextDoc, overrides: dict[str, str], *, model: str, created_at: datetime) -> str:
    blocks = render_blocks(doc, overrides)
    return (
        _tidy(
            _env.get_template("markdown/document.j2").render(
                title=plain_title(doc.title),
                summary=overrides.get("summary", doc.summary),
                doc=doc,
                blocks=blocks,
                analysed=created_at.date().isoformat(),
                model=model,
            )
        )
        + "\n"
    )


def render_pack(
    doc: ContextDoc, overrides: dict[str, str], *, analysis_id: str, version: int
) -> tuple[str, int]:
    """Compact, tagged block for pasting into an LLM, with its token count (blueprint §8)."""
    text = _tidy(
        _env.get_template("pack.j2").render(
            doc=doc,
            analysis_id=analysis_id,
            version=version,
            summary=overrides.get("summary", doc.summary),
            elements=elements(doc),
            structure=overrides.get("payload", render_block(doc, "payload")),
            low=get_settings().verify_threshold,
        )
    )
    return text + "\n", estimate_tokens(text)


def render_design_tokens(doc: ContextDoc, *, analysis_id: str) -> dict:
    """UI mode only: palette, type scale and spacing guesses, component tree (blueprint §8)."""
    if doc.payload.mode != "ui":
        raise ValueError("design tokens exist for UI screenshots only")
    p = doc.payload
    w = int(doc.image_meta.get("width") or 1000)
    h = int(doc.image_meta.get("height") or 1000)

    def px(box: list[int] | None) -> dict | None:
        if not box:
            return None
        return {
            "x": round(box[1] / 1000 * w),
            "y": round(box[0] / 1000 * h),
            "w": round((box[3] - box[1]) / 1000 * w),
            "h": round((box[2] - box[0]) / 1000 * h),
        }

    heights = sorted(
        {
            round((t.box_2d[2] - t.box_2d[0]) / 1000 * h)
            for t in doc.text
            if t.box_2d and t.role in ("heading", "body")
        }
    )
    gaps = []
    comps = [c for c in p.components if c.box_2d]
    for a in comps:
        for b in comps:
            if a is not b and a.parent_id == b.parent_id and a.box_2d and b.box_2d:
                gap = (b.box_2d[0] - a.box_2d[2]) / 1000 * h
                if 2 <= gap <= 96:
                    gaps.append(gap)
    unit = 4 if not gaps else max(4, round(statistics.median(gaps) / 4) * 4)

    nodes = {
        c.id: {"id": c.id, "kind": c.kind, "label": c.label, "bounds": px(c.box_2d), "children": []}
        for c in p.components
    }
    roots = [
        {"id": r.id, "kind": "region", "label": r.name, "bounds": px(r.box_2d), "children": []}
        for r in p.regions
    ]
    index = {**{r["id"]: r for r in roots}, **nodes}
    for c in p.components:
        parent = index.get(c.parent_id or "")
        (parent["children"] if parent else roots).append(nodes[c.id])

    return {
        "$schema": "https://design-tokens.github.io/community-group/format/",
        "source": {
            "analysis_id": analysis_id,
            "image": {"width": w, "height": h},
            "note": "type and spacing are estimates",
        },
        "color": {
            f"palette-{i + 1}": {"$type": "color", "$value": c.hex, "share": c.share}
            for i, c in enumerate(doc.palette)
        },
        "typography": {
            "hints": p.typography_hints,
            "observedLineHeightsPx": heights[:8],
        },
        "spacing": {"unit": {"$type": "dimension", "$value": f"{unit}px"}},
        "layout": p.layout_type,
        "components": roots,
    }


def design_tokens_json(doc: ContextDoc, *, analysis_id: str) -> str:
    return json.dumps(render_design_tokens(doc, analysis_id=analysis_id), indent=2, ensure_ascii=False) + "\n"
