"""Personal access tokens for the MCP server. The secret is shown once; only its hash is stored."""

from __future__ import annotations

from app.core.errors import NotFound
from app.core.security import hash_token, new_token
from app.db.session import fetch_all, fetch_one, tx


def _out(r: dict) -> dict:
    return {
        "id": str(r["id"]),
        "label": r["label"],
        "prefix": r["prefix"],
        "createdAt": r["created_at"].isoformat().replace("+00:00", "Z"),
        "lastUsedAt": r["last_used_at"].isoformat().replace("+00:00", "Z") if r["last_used_at"] else None,
    }


async def list_(owner: str) -> list[dict]:
    async with tx() as conn:
        return [
            _out(r)
            for r in await fetch_all(
                conn, "select * from api_tokens where owner_id=:o order by created_at desc", o=owner
            )
        ]


async def create(owner: str, label: str) -> dict:
    secret, prefix = new_token()
    async with tx() as conn:
        r = await fetch_one(
            conn,
            "insert into api_tokens (owner_id, token_hash, prefix, label) values (:o, :h, :p, :l) returning *",
            o=owner,
            h=hash_token(secret),
            p=prefix,
            l=(label.strip() or "MCP token")[:80],
        )
    assert r
    return {"token": _out(r), "secret": secret}


async def revoke(owner: str, token_id: str) -> None:
    async with tx() as conn:
        try:
            r = await fetch_one(
                conn,
                "delete from api_tokens where id=cast(:id as uuid) and owner_id=:o returning id",
                id=token_id,
                o=owner,
            )
        except Exception:  # noqa: BLE001
            r = None
    if not r:
        raise NotFound("Token")
