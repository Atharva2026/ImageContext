"""Hybrid search: Postgres full-text + vector similarity, fused with Reciprocal Rank Fusion (blueprint §10)."""

from __future__ import annotations

import re

import numpy as np

from app.core.config import get_settings
from app.db.session import fetch_all, has_pgvector, tx
from app.search.embed import embed_texts, vector_literal
from app.storage import get_storage


def _tsquery(q: str) -> str | None:
    words = re.findall(r"[\w]+", q.lower())
    if not words:
        return None
    # every word must match; the last one as a prefix so results appear while typing
    return " & ".join([*(w for w in words[:-1]), f"{words[-1]}:*"])


def _match(label: str | None, q: str) -> list[int] | None:
    if not label:
        return None
    i = label.lower().find(q.strip().lower())
    return [i, i + len(q.strip())] if i >= 0 and q.strip() else None


async def search(
    owner_id: str, q: str, *, project_id: str | None = None, mode: str | None = None, limit: int = 20
) -> list[dict]:
    q = q.strip()[:200]
    if not q:
        return []
    s = get_settings()
    filters = "c.owner_id = :owner"
    params: dict = {"owner": owner_id, "like": f"%{q}%"}
    if project_id:
        filters += " and c.project_id = :project"
        params["project"] = project_id
    if mode:
        filters += " and c.mode = :mode"
        params["mode"] = mode

    tsq = _tsquery(q)
    params["tsq"] = tsq or ""
    async with tx() as conn:
        text_rows = await fetch_all(
            conn,
            f"""
            select c.id from context_chunks c
            where {filters} and ((:tsq <> '' and c.tsv @@ to_tsquery('simple', :tsq)) or c.content ilike :like)
            order by (case when c.content ilike :like then 1 else 0 end) desc,
                     ts_rank_cd(c.tsv, to_tsquery('simple', coalesce(nullif(:tsq, ''), 'x'))) desc
            limit 50
            """,
            **params,
        )
        qvec = (await embed_texts([q], query=True))[0]
        if await has_pgvector():
            vec_rows = await fetch_all(
                conn,
                f"""
                select c.id, 1 - (c.embedding <=> cast(:qvec as vector)) as sim from context_chunks c
                where {filters} and c.embedding is not null
                order by c.embedding <=> cast(:qvec as vector) limit 50
                """,
                qvec=vector_literal(qvec),
                **params,
            )
        else:  # no pgvector locally: cosine in numpy over the (filtered) user's chunks
            rows = await fetch_all(
                conn,
                f"select c.id, c.embedding from context_chunks c where {filters} and c.embedding is not null limit 5000",
                **params,
            )
            vec_rows = []
            if rows:
                m = np.array([r["embedding"] for r in rows], dtype=np.float32)
                qv = np.array(qvec, dtype=np.float32)
                sims = m @ qv / ((np.linalg.norm(m, axis=1) * (np.linalg.norm(qv) or 1)) + 1e-9)
                order = np.argsort(-sims)[:50]
                vec_rows = [{"id": rows[i]["id"], "sim": float(sims[i])} for i in order]
        vec_rows = [r for r in vec_rows if r["sim"] >= s.min_similarity]

        scores: dict = {}
        for rank, r in enumerate(text_rows):
            scores[r["id"]] = scores.get(r["id"], 0) + 1 / (s.rrf_k + rank + 1)
        for rank, r in enumerate(vec_rows):
            scores[r["id"]] = scores.get(r["id"], 0) + 1 / (s.rrf_k + rank + 1)
        if not scores:
            return []
        top = sorted(scores, key=lambda k: -scores[k])[:limit]
        details = await fetch_all(
            conn,
            """
            select c.id, c.analysis_id, c.element_id, c.section, c.label, c.kind, c.box_2d, c.content, c.mode,
                   a.project_id, v.json_content->>'title' as title,
                   i.storage_path, i.width, i.height, i.original_filename
            from context_chunks c
            join analyses a on a.id = c.analysis_id
            join images i on i.id = a.image_id
            left join context_versions v on v.id = a.current_version_id
            where c.id = any(:ids)
            """,
            ids=top,
        )
    by_id = {d["id"]: d for d in details}
    storage = get_storage()
    urls: dict[str, str] = {}
    for d in details:
        if d["storage_path"] not in urls:
            urls[d["storage_path"]] = await storage.signed_url(d["storage_path"])
    text_ids = {r["id"] for r in text_rows}
    out = []
    for cid in top:
        d = by_id.get(cid)
        if not d:
            continue
        out.append(
            {
                "analysisId": str(d["analysis_id"]),
                "elementId": d["element_id"],
                "section": d["section"],
                "label": d["label"] or d["section"],
                "kind": d["kind"],
                "box": d["box_2d"],
                "match": _match(d["label"], q),
                "snippet": d["content"][:240],
                "mode": d["mode"],
                "title": d["title"],
                "projectId": str(d["project_id"]) if d["project_id"] else None,
                "image": {
                    "url": urls[d["storage_path"]],
                    "width": d["width"],
                    "height": d["height"],
                    "filename": d["original_filename"],
                },
                "score": round(scores[cid], 5),
                "via": "both"
                if cid in text_ids and any(r["id"] == cid for r in vec_rows)
                else ("text" if cid in text_ids else "vector"),
            }
        )
    return out
