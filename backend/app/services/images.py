"""Upload: ingest + sanitise, dedup by hash per user, near-duplicate warning by perceptual hash."""

from __future__ import annotations

from app.core.config import get_settings
from app.core.errors import NotFound
from app.db.session import execute, fetch_all, fetch_one, tx
from app.pipeline.imaging import hamming
from app.pipeline.ingest import Ingested, ingest
from app.storage import get_storage


def _out(row: dict, url: str, **extra) -> dict:
    return {
        "id": str(row["id"]),
        "url": url,
        "filename": row["original_filename"],
        "width": row["width"],
        "height": row["height"],
        "bytes": row["bytes"],
        "sha256": row["sha256"],
        "exifStripped": row["exif_stripped"],
        "projectId": str(row["project_id"]) if row["project_id"] else None,
        **extra,
    }


async def upload(
    owner: str, raw: bytes, filename: str, project_id: str | None, *, ingested: Ingested | None = None
) -> dict:
    s = get_settings()
    ing = ingested or ingest(raw)
    name = (filename or "image").rsplit("/", 1)[-1][:200]
    storage = get_storage()
    async with tx() as conn:
        if project_id:
            p = await fetch_one(
                conn,
                "select id from projects where id=cast(:p as uuid) and owner_id=:o",
                p=project_id,
                o=owner,
            )
            if not p:
                raise NotFound("Project")
        existing = await fetch_one(
            conn, "select * from images where owner_id=:o and sha256=:h", o=owner, h=ing.sha256
        )
        if existing:
            return _out(
                existing,
                await storage.signed_url(existing["storage_path"]),
                duplicate=True,
                nearDuplicate=None,
            )
        others = await fetch_all(
            conn,
            "select id, original_filename, phash from images where owner_id=:o order by created_at desc limit 500",
            o=owner,
        )
    near = None
    for o in others:
        d = hamming(ing.phash, o["phash"])
        if d <= s.near_duplicate_distance and (near is None or d < near["distance"]):
            near = {"imageId": str(o["id"]), "filename": o["original_filename"], "distance": d}
    ext = "jpg" if ing.mime_type == "image/jpeg" else "png"
    path = f"{owner}/{ing.sha256}.{ext}"
    await storage.put(path, ing.data, ing.mime_type)
    async with tx() as conn:
        row = await fetch_one(
            conn,
            """
            insert into images (owner_id, project_id, storage_path, original_filename, mime_type, bytes, width, height,
                                sha256, phash, exif_stripped, original_meta)
            values (:o, cast(:p as uuid), :path, :name, :mime, :b, :w, :h, :sha, :ph, true, cast(:meta as jsonb))
            on conflict (owner_id, sha256) do update set storage_path = excluded.storage_path
            returning *
            """,
            o=owner,
            p=project_id,
            path=path,
            name=name,
            mime=ing.mime_type,
            b=len(ing.data),
            w=ing.width,
            h=ing.height,
            sha=ing.sha256,
            ph=ing.phash,
            meta=__import__("json").dumps({**ing.original, **ing.timings}),
        )
    assert row
    return _out(row, await storage.signed_url(path), duplicate=False, nearDuplicate=near)


async def delete(owner: str, image_id: str) -> None:
    """Hard delete: image, analyses, versions, chunks and chats (cascade), and the storage object."""
    async with tx() as conn:
        row = await fetch_one(
            conn,
            "delete from images where id=cast(:id as uuid) and owner_id=:o returning storage_path",
            id=image_id,
            o=owner,
        )
    if not row:
        raise NotFound("Image")
    await get_storage().delete(row["storage_path"])


async def delete_account(owner: str) -> None:
    async with tx() as conn:
        paths = await fetch_all(conn, "select storage_path from images where owner_id=:o", o=owner)
        await execute(conn, "delete from profiles where id=:o", o=owner)
    for p in paths:
        await get_storage().delete(p["storage_path"])
