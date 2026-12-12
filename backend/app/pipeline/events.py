"""Progress events. Stored in job_events so any API process can stream them over SSE and a client
that reconnects (Last-Event-ID) gets what it missed."""

from __future__ import annotations

import asyncio
import json

from app.db.session import execute, tx

_waiters: dict[str, asyncio.Event] = {}


def waiter(analysis_id: str) -> asyncio.Event:
    return _waiters.setdefault(analysis_id, asyncio.Event())


async def emit(analysis_id: str, event: str, data: dict) -> None:
    async with tx() as conn:
        await execute(
            conn,
            "insert into job_events (analysis_id, event, data) values (:a, :e, cast(:d as jsonb))",
            a=analysis_id,
            e=event,
            d=json.dumps(data, ensure_ascii=False),
        )
    ev = _waiters.get(analysis_id)
    if ev:
        ev.set()
