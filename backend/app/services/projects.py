from __future__ import annotations

from app.core.errors import AppError, NotFound
from app.db.session import fetch_all, fetch_one, tx
from app.storage import get_storage


def _out(r: dict) -> dict:
    return {
        "id": str(r["id"]),
        "name": r["name"],
        "description": r["description"],
        "createdAt": r["created_at"].isoformat().replace("+00:00", "Z"),
        "updatedAt": r["updated_at"].isoformat().replace("+00:00", "Z"),
    }


async def list_(owner: str) -> list[dict]:
    async with tx() as conn:
        rows = await fetch_all(
            conn,
            """
            select p.*, (select count(*) from analyses a where a.project_id = p.id) as count,
                   (select i.storage_path from analyses a join images i on i.id = a.image_id
                    where a.project_id = p.id order by a.created_at desc limit 1) as cover
            from projects p where p.owner_id = :o order by p.updated_at desc
            """,
            o=owner,
        )
    storage = get_storage()
    return [
        {
            **_out(r),
            "count": r["count"],
            "cover": await storage.signed_url(r["cover"]) if r["cover"] else None,
        }
        for r in rows
    ]


async def get(owner: str, project_id: str) -> dict:
    async with tx() as conn:
        try:
            r = await fetch_one(
                conn,
                "select * from projects where id=cast(:id as uuid) and owner_id=:o",
                id=project_id,
                o=owner,
            )
        except Exception:  # noqa: BLE001
            r = None
    if not r:
        raise NotFound("Project")
    return _out(r)


async def create(owner: str, name: str, description: str) -> dict:
    name = name.strip()
    if not name:
        raise AppError("INVALID_NAME", "A project needs a name.", 422)
    async with tx() as conn:
        r = await fetch_one(
            conn,
            "insert into projects (owner_id, name, description) values (:o, :n, :d) returning *",
            o=owner,
            n=name[:120],
            d=description.strip()[:1000],
        )
    assert r
    return _out(r)


async def update(owner: str, project_id: str, name: str | None, description: str | None) -> dict:
    await get(owner, project_id)
    async with tx() as conn:
        r = await fetch_one(
            conn,
            """update projects set name = coalesce(:n, name), description = coalesce(:d, description), updated_at = now()
               where id = cast(:id as uuid) and owner_id = :o returning *""",
            n=name.strip()[:120] if name else None,
            d=description,
            id=project_id,
            o=owner,
        )
    assert r
    return _out(r)


async def delete(owner: str, project_id: str) -> None:
    await get(owner, project_id)
    async with tx() as conn:
        await fetch_one(
            conn,
            "delete from projects where id=cast(:id as uuid) and owner_id=:o returning id",
            id=project_id,
            o=owner,
        )
