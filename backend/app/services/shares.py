"""Read-only share links (capability URLs). Anyone with the link sees the analysis as it is now — current
version, image through a short-lived signed URL — and nothing else: no chat, costs, ids or project."""

from __future__ import annotations

import secrets

from app.core.config import get_settings
from app.core.errors import AppError, NotFound
from app.db.session import fetch_all, fetch_one, tx
from app.services.analyses import _analysis, view

MAX_ACTIVE_PER_ANALYSIS = 10
PUBLIC_FIELDS = ("title", "imageType", "summary", "mode", "elements", "palette", "tables", "tags", "version")


def _url(token: str) -> str:
    return f"{get_settings().public_app_url.rstrip('/')}/s/{token}"


def _row(r: dict) -> dict:
    return {
        "id": str(r["id"]),
        "token": r["token"],
        "url": _url(r["token"]),
        "createdAt": r["created_at"].isoformat(),
        "views": r["view_count"],
        "lastViewedAt": r["last_viewed_at"].isoformat() if r["last_viewed_at"] else None,
    }


async def create(owner: str, analysis_id: str) -> dict:
    async with tx() as conn:
        a = await _analysis(conn, owner, analysis_id)
        if a["status"] not in ("succeeded", "partial"):
            raise AppError("NOT_READY", "Only a finished analysis can be shared.", 409)
        n = await fetch_one(
            conn,
            "select count(*) as n from shares where analysis_id=:a and revoked_at is null",
            a=a["id"],
        )
        if n["n"] >= MAX_ACTIVE_PER_ANALYSIS:
            raise AppError(
                "SHARE_LIMIT", f"An analysis can have at most {MAX_ACTIVE_PER_ANALYSIS} active links.", 429
            )
        r = await fetch_one(
            conn,
            """insert into shares (owner_id, analysis_id, token) values (:o, :a, :t)
               returning id, token, created_at, view_count, last_viewed_at""",
            o=owner,
            a=a["id"],
            t=secrets.token_urlsafe(18),
        )
    return _row(r)


async def list_for(owner: str, analysis_id: str) -> list[dict]:
    async with tx() as conn:
        a = await _analysis(conn, owner, analysis_id)
        rows = await fetch_all(
            conn,
            """select id, token, created_at, view_count, last_viewed_at from shares
               where analysis_id=:a and owner_id=:o and revoked_at is null order by created_at desc""",
            a=a["id"],
            o=owner,
        )
    return [_row(r) for r in rows]


async def revoke(owner: str, share_id: str) -> None:
    async with tx() as conn:
        r = await fetch_one(
            conn,
            """update shares set revoked_at = now()
               where id = cast(:id as uuid) and owner_id = :o and revoked_at is null returning id""",
            id=share_id,
            o=owner,
        )
    if not r:
        raise NotFound("Share link")


async def public_view(token: str) -> dict:
    """What a visitor sees. Revoked, unknown and deleted all look the same: not found."""
    if not (20 <= len(token) <= 64) or not token.replace("-", "").replace("_", "").isalnum():
        raise NotFound("Shared analysis")
    async with tx() as conn:
        r = await fetch_one(
            conn,
            """update shares set view_count = view_count + 1, last_viewed_at = now()
               where token = :t and revoked_at is null returning owner_id, analysis_id, created_at""",
            t=token,
        )
    if not r:
        raise NotFound("Shared analysis")
    v = await view(str(r["owner_id"]), str(r["analysis_id"]))
    out = {k: v.get(k) for k in PUBLIC_FIELDS}
    out["image"] = {k: v["image"][k] for k in ("url", "width", "height", "filename")}
    out["blocks"] = [{"path": b["path"], "title": b["title"], "content": b["content"]} for b in v["blocks"]]
    out["sharedAt"] = r["created_at"].isoformat()
    out["analysedAt"] = v["createdAt"]
    return out
