"""Stage 10: write a context version, update stats, chunk and embed for search (blueprint §5)."""

from __future__ import annotations

import json
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncConnection

from app.db.session import execute, fetch_one, has_pgvector
from app.pipeline.render import render_markdown
from app.schemas.context import ContextDoc
from app.search.chunk import chunks
from app.search.embed import embed_texts, vector_literal


async def write_version(
    conn: AsyncConnection,
    *,
    analysis_id: str,
    owner_id: str,
    doc: ContextDoc,
    overrides: dict[str, str],
    source: str,
    edited_paths: list[str],
    model: str,
    note: str | None = None,
    created_at: datetime | None = None,
) -> tuple[str, int]:
    row = await fetch_one(
        conn,
        "select coalesce(max(version_no), 0) + 1 as n from context_versions where analysis_id = :a",
        a=analysis_id,
    )
    version_no = int(row["n"]) if row else 1
    markdown = render_markdown(doc, overrides, model=model, created_at=created_at or datetime.now(UTC))
    new = await fetch_one(
        conn,
        """
        insert into context_versions (analysis_id, owner_id, version_no, json_content, markdown, overrides,
                                      source, edited_paths, note)
        values (:a, :o, :n, cast(:j as jsonb), :md, cast(:ov as jsonb), :src, :paths, :note)
        returning id
        """,
        a=analysis_id,
        o=owner_id,
        n=version_no,
        j=doc.model_dump_json(),
        md=markdown,
        ov=json.dumps(overrides, ensure_ascii=False),
        src=source,
        paths=edited_paths,
        note=note,
    )
    assert new
    await execute(
        conn, "update analyses set current_version_id = :v where id = :a", v=new["id"], a=analysis_id
    )
    return str(new["id"]), version_no


async def prepare_chunks(doc: ContextDoc, overrides: dict[str, str]) -> list[dict]:
    """Embeddings are computed before the transaction so no DB connection waits on the network."""
    items = chunks(doc, overrides)
    vectors = await embed_texts([c["content"] for c in items])
    for c, v in zip(items, vectors):
        c["embedding"] = v
    return items


async def write_chunks(
    conn: AsyncConnection,
    *,
    analysis_id: str,
    owner_id: str,
    project_id: str | None,
    mode: str,
    items: list[dict],
) -> int:
    await execute(conn, "delete from context_chunks where analysis_id = :a", a=analysis_id)
    pgv = await has_pgvector()
    emb_sql = "cast(:emb as vector)" if pgv else "cast(:emb as real[])"
    for c in items:
        await execute(
            conn,
            f"""
            insert into context_chunks (analysis_id, owner_id, project_id, mode, section, element_id, label, kind,
                                        box_2d, content, embedding)
            values (:a, :o, :p, :m, :sec, :el, :label, :kind, :box, :content, {emb_sql})
            """,
            a=analysis_id,
            o=owner_id,
            p=project_id,
            m=mode,
            sec=c["section"],
            el=c["element_id"],
            label=c["label"],
            kind=c["kind"],
            box=c["box_2d"],
            content=c["content"],
            emb=vector_literal(c["embedding"]) if pgv else c["embedding"],
        )
    return len(items)
