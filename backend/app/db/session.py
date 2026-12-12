"""Async engine and small helpers. Queries are explicit SQL: the queue, full-text and vector search
need Postgres features that an ORM would only hide."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, create_async_engine

from app.core.config import get_settings

_engine: AsyncEngine | None = None
_has_pgvector: bool | None = None


def engine() -> AsyncEngine:
    global _engine
    if _engine is None:
        _engine = create_async_engine(
            get_settings().database_url, pool_size=10, max_overflow=10, pool_pre_ping=True
        )
    return _engine


async def dispose_engine() -> None:
    global _engine, _has_pgvector
    if _engine is not None:
        await _engine.dispose()
    _engine, _has_pgvector = None, None


@asynccontextmanager
async def tx() -> AsyncIterator[AsyncConnection]:
    """One transaction; commits on success, rolls back on error."""
    async with engine().begin() as conn:
        yield conn


async def fetch_one(conn: AsyncConnection, sql: str, **params: Any) -> dict | None:
    row = (await conn.execute(text(sql), params)).mappings().first()
    return dict(row) if row else None


async def fetch_all(conn: AsyncConnection, sql: str, **params: Any) -> list[dict]:
    return [dict(r) for r in (await conn.execute(text(sql), params)).mappings().all()]


async def execute(conn: AsyncConnection, sql: str, **params: Any) -> int:
    return (await conn.execute(text(sql), params)).rowcount


async def has_pgvector() -> bool:
    """The embedding column is pgvector `vector` when the extension exists, else `real[]`."""
    global _has_pgvector
    if _has_pgvector is None:
        async with tx() as conn:
            row = await fetch_one(
                conn,
                "select udt_name from information_schema.columns where table_name='context_chunks' and column_name='embedding'",
            )
        _has_pgvector = bool(row and row["udt_name"] == "vector")
    return _has_pgvector
