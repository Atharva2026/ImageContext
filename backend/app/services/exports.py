"""Exports are generated on demand from the current version — nothing is stored (blueprint §8, §11)."""

from __future__ import annotations

import csv
import io
import json
import zipfile

from app.core.errors import AppError
from app.pipeline.render import design_tokens_json, plain_title, render_markdown, render_pack
from app.services.analyses import _load_current


def table_csv(rows: list[list[str]]) -> str:
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n").writerows(rows)
    return buf.getvalue()


def _yaml_str(s: str) -> str:
    return json.dumps(s, ensure_ascii=False)  # a JSON string is a valid YAML scalar


def obsidian_note(
    doc, body_md: str, *, image_name: str, analysis_id: str, filename: str, analysed: str
) -> str:
    """Markdown with Obsidian frontmatter and the image embedded as a wiki link."""
    tags = ["imagecontext", doc.payload.mode] + [
        "".join(c if c.isalnum() else "-" for c in t.lower()).strip("-") for t in doc.tags
    ]
    tags = [t for t in dict.fromkeys(tags) if t]
    front = "\n".join(
        [
            "---",
            f"title: {_yaml_str(plain_title(doc.title))}",
            f"tags: [{', '.join(tags)}]",
            f"mode: {doc.payload.mode}",
            f"analysed: {analysed}",
            f"source: {_yaml_str(filename)}",
            f"imagecontext_id: {analysis_id}",
            "---",
        ]
    )
    title, _, rest = body_md.partition("\n")
    return f"{front}\n{title}\n\n![[{image_name}]]\n{rest}"


async def export(
    owner: str, analysis_id: str, fmt: str, table: int = 1
) -> tuple[str | bytes, str, str, dict]:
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
    if fmt == "obsidian":
        from app.providers.base import image_mime
        from app.storage import get_storage

        image = await get_storage().get(a["storage_path"])
        ext = {"image/jpeg": "jpg", "image/webp": "webp"}.get(image_mime(image), "png")
        image_name = f"{slug}.{ext}"
        note = obsidian_note(
            doc,
            render_markdown(doc, overrides, model=a["model"] or "", created_at=a["created_at"]),
            image_name=image_name,
            analysis_id=str(a["id"]),
            filename=a["original_filename"],
            analysed=a["created_at"].date().isoformat(),
        )
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(f"{slug}/{slug}.md", note)
            z.writestr(f"{slug}/{image_name}", image)
        return buf.getvalue(), "application/zip", f"{slug}.obsidian.zip", {}
    if fmt == "csv":
        if not doc.tables:
            raise AppError("NOT_AVAILABLE", "No tables were found in this image.", 422)
        if not 1 <= table <= len(doc.tables):
            raise AppError("NOT_FOUND", f"There is no table {table}; this image has {len(doc.tables)}.", 404)
        suffix = f"-table-{table}" if len(doc.tables) > 1 else "-table"
        return table_csv(doc.tables[table - 1].rows), "text/csv", f"{slug}{suffix}.csv", {}
    raise AppError("INVALID_FORMAT", "format must be md, json, pack, tokens, csv or obsidian.", 422)
