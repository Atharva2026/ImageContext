"""Batches: several images and/or PDFs in one go. Every PDF page becomes an image, every image an analysis.

All files are checked (decoded, sanitised, counted against today's quota) before anything is stored, so a
bad page or an over-quota batch fails the whole upload instead of leaving half a batch behind.
"""

from __future__ import annotations

import asyncio

from app.core.config import get_settings
from app.core.errors import AppError, NotFound
from app.db.session import fetch_all, fetch_one, tx
from app.pipeline.ingest import ingest
from app.pipeline.pdf import is_pdf, render_pages
from app.services import analyses, images, usage
from app.storage import get_storage


async def _expand(files: list[tuple[bytes, str]]) -> list[tuple[bytes, str]]:
    items: list[tuple[bytes, str]] = []
    for raw, name in files:
        if is_pdf(raw):
            pages = await asyncio.to_thread(render_pages, raw)
            stem = name.rsplit("/", 1)[-1]
            items += [(p, f"{stem} · p{i}") for i, p in enumerate(pages, 1)]
        else:
            items.append((raw, name))
    return items


async def create(
    owner: str, files: list[tuple[bytes, str]], mode: str, project_id: str | None, label: str | None
) -> dict:
    s = get_settings()
    if not files:
        raise AppError("EMPTY_FILE", "Add at least one file.", 400)
    items = await _expand(files)
    if len(items) > s.max_batch_items:
        raise AppError(
            "BATCH_TOO_LARGE",
            f"A batch can have at most {s.max_batch_items} pages; this one has {len(items)}.",
            413,
        )
    ingested = []
    for raw, name in items:
        try:
            ingested.append(await asyncio.to_thread(ingest, raw))
        except AppError as exc:
            raise AppError(exc.code, f"{name}: {exc.message}", exc.status) from None

    async with tx() as conn:
        left, quota = await usage.remaining(conn, owner)
        if len(items) > left:
            raise AppError(
                "QUOTA_EXCEEDED",
                f"This batch has {len(items)} pages, but you have {left} of {quota} analyses left today.",
                429,
            )
        if project_id and not await fetch_one(
            conn,
            "select 1 from projects where id = cast(:p as uuid) and owner_id = :o",
            p=project_id,
            o=owner,
        ):
            raise NotFound("Project")
        default_label = files[0][1] if len(files) == 1 else f"{len(files)} files"
        batch = await fetch_one(
            conn,
            "insert into batches (owner_id, project_id, label) values (:o, cast(:p as uuid), :l) returning id",
            o=owner,
            p=project_id,
            l=((label or "").strip() or default_label)[:200],
        )
    assert batch
    batch_id = str(batch["id"])
    ids = []
    for i, ((raw, name), ing) in enumerate(zip(items, ingested, strict=True)):
        img = await images.upload(owner, raw, name, project_id, ingested=ing)
        res = await analyses.create(
            owner, img["id"], mode, None, project_id, batch_id=batch_id, batch_index=i
        )
        ids.append(res["analysis_id"])
    return {"batch_id": batch_id, "analysis_ids": ids, "items": len(ids)}


async def get(owner: str, batch_id: str) -> dict:
    async with tx() as conn:
        b = await fetch_one(
            conn,
            "select * from batches where id = cast(:b as uuid) and owner_id = :o",
            b=batch_id,
            o=owner,
        )
        if not b:
            raise NotFound("Batch")
        rows = await fetch_all(
            conn,
            """
            select a.id, a.status, a.mode_detected, a.mode_requested, a.batch_index, a.error_code,
                   v.json_content->>'title' as title,
                   i.storage_path, i.width, i.height, i.original_filename
            from analyses a
            join images i on i.id = a.image_id
            left join context_versions v on v.id = a.current_version_id
            where a.batch_id = :b and a.owner_id = :o
            order by a.batch_index
            """,
            b=b["id"],
            o=owner,
        )
    storage = get_storage()
    items = [
        {
            "id": str(r["id"]),
            "index": r["batch_index"],
            "status": r["status"],
            "mode": r["mode_detected"] or r["mode_requested"],
            "title": r["title"],
            "errorCode": r["error_code"],
            "image": {
                "url": await storage.signed_url(r["storage_path"]),
                "width": r["width"],
                "height": r["height"],
                "filename": r["original_filename"],
            },
        }
        for r in rows
    ]
    counts: dict[str, int] = {}
    for it in items:
        counts[it["status"]] = counts.get(it["status"], 0) + 1
    done = sum(counts.get(k, 0) for k in ("succeeded", "partial", "failed"))
    return {
        "id": str(b["id"]),
        "label": b["label"],
        "projectId": str(b["project_id"]) if b["project_id"] else None,
        "createdAt": b["created_at"].isoformat(),
        "total": len(items),
        "done": done,
        "counts": counts,
        "items": items,
    }
