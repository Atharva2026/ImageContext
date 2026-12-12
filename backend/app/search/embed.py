"""Embeddings through the provider; stored as pgvector when available, else as real[]."""

from __future__ import annotations

from app.providers.base import get_provider


async def embed_texts(texts: list[str], *, query: bool = False) -> list[list[float]]:
    if not texts:
        return []
    return await get_provider().embed(texts, query=query)


def vector_literal(vec: list[float]) -> str:
    return "[" + ",".join(f"{v:.6f}" for v in vec) + "]"
