"""Exports are generated on demand from the current version — nothing is stored (blueprint §8, §11)."""

from __future__ import annotations

import json

from app.core.errors import AppError
from app.pipeline.render import design_tokens_json, plain_title, render_markdown, render_pack
from app.services.analyses import _load_current


async def export(owner: str, analysis_id: str, fmt: str) -> tuple[str, str, str, dict]:
    """Returns (body, media type, filename, extra headers)."""
    a, doc, overrides = await _load_current(owner, analysis_id)
    slug = (
        "".join(c if c.isalnum() else "-" for c in plain_title(doc.title).lower()).strip("-")[:48]
        or "context"
    )
    if fmt == "md":
        return (
            render_markdown(doc, overrides, model=a["model"] or "", created_at=a["created_at"]),
            "text/markdown",
            f"{slug}.md",
            {},
        )
    if fmt == "json":
        return (
            json.dumps(doc.model_dump(), ensure_ascii=False, indent=2) + "\n",
            "application/json",
            f"{slug}.json",
            {},
        )
    if fmt == "pack":
        from app.db.session import fetch_one, tx

        async with tx() as conn:
            v = await fetch_one(
                conn, "select version_no from context_versions where id=:v", v=a["current_version_id"]
            )
        text, tokens = render_pack(
            doc, overrides, analysis_id=str(a["id"]), version=v["version_no"] if v else 1
        )
        return text, "text/plain", f"{slug}.context.txt", {"X-Token-Count": str(tokens)}
    if fmt == "tokens":
        if doc.payload.mode != "ui":
            raise AppError("NOT_AVAILABLE", "Design tokens exist for UI screenshots only.", 422)
        return (
            design_tokens_json(doc, analysis_id=str(a["id"])),
            "application/json",
            f"{slug}.tokens.json",
            {},
        )
    raise AppError("INVALID_FORMAT", "format must be md, json, pack or tokens.", 422)
