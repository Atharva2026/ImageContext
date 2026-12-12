"""Postgres is the queue (blueprint §4, §15): jobs are claimed with FOR UPDATE SKIP LOCKED, kept alive with a
heartbeat, and re-queued with run_after on provider pressure. The worker only talks to the jobs table, so it
can move to its own process later without code changes."""

from __future__ import annotations

import asyncio
import random

from app.core.config import get_settings
from app.core.logging import log
from app.db.session import execute, fetch_one, tx
from app.pipeline.runner import RetryLater, fail_by_id, run_analysis
from app.providers.base import breaker

_wake = asyncio.Event()


def wake() -> None:
    _wake.set()


async def enqueue(conn, analysis_id: str, kind: str = "analyze") -> None:
    await execute(conn, "insert into jobs (analysis_id, kind) values (:a, :k)", a=analysis_id, k=kind)


async def claim() -> dict | None:
    async with tx() as conn:
        return await fetch_one(
            conn,
            """
            update jobs set status='running', locked_at=now(), heartbeat_at=now(), attempts=attempts+1
            where id = (
              select id from jobs where status='queued' and run_after <= now()
              order by run_after limit 1 for update skip locked
            )
            returning id, analysis_id, kind, attempts
            """,
        )


async def _heartbeat(job_id: str) -> None:
    s = get_settings()
    while True:
        await asyncio.sleep(s.job_heartbeat_s)
        async with tx() as conn:
            await execute(
                conn, "update jobs set heartbeat_at=now() where id=:id and status='running'", id=job_id
            )


async def process(job: dict) -> None:
    s = get_settings()
    job_id, analysis_id = str(job["id"]), str(job["analysis_id"])
    hb = asyncio.create_task(_heartbeat(job_id))
    try:
        await run_analysis(analysis_id)
        async with tx() as conn:
            await execute(conn, "update jobs set status='done', locked_at=null where id=:id", id=job_id)
    except RetryLater as exc:
        if job["attempts"] >= s.job_max_attempts:
            await _give_up(
                job_id,
                analysis_id,
                "PROVIDER_UNAVAILABLE",
                "The vision provider is busy. Try again in a minute.",
                str(exc),
            )
        else:
            delay = 5 * 2 ** job["attempts"] * (0.5 + random.random())
            async with tx() as conn:
                await execute(
                    conn,
                    """update jobs set status='queued', locked_at=null, last_error=:e,
                       run_after=now() + make_interval(secs => :d) where id=:id""",
                    e=str(exc)[:500],
                    d=delay,
                    id=job_id,
                )
            log.info("job requeued", extra={"job_id": job_id, "attempt": job["attempts"]})
    except Exception as exc:  # noqa: BLE001 — never let one job kill the worker
        log.exception("job crashed", extra={"job_id": job_id})
        await _give_up(
            job_id,
            analysis_id,
            "INTERNAL_ERROR",
            "Something went wrong while analysing this image.",
            repr(exc),
        )
    finally:
        hb.cancel()


async def _give_up(job_id: str, analysis_id: str, code: str, message: str, detail: str) -> None:
    async with tx() as conn:
        await execute(
            conn, "update jobs set status='failed', last_error=:e where id=:id", e=detail[:500], id=job_id
        )
    await fail_by_id(analysis_id, code, message)


async def worker_loop(n: int, stop: asyncio.Event) -> None:
    s = get_settings()
    while not stop.is_set():
        if breaker().is_open:  # provider down: pause instead of burning retries
            await asyncio.sleep(1)
            continue
        job = await claim()
        if job is None:
            _wake.clear()
            try:
                await asyncio.wait_for(_wake.wait(), timeout=s.worker_poll_s * 4)
            except TimeoutError:
                pass
            continue
        await process(job)


async def sweep_once() -> int:
    """Re-queue running jobs whose heartbeat went stale (server restarted mid-job)."""
    s = get_settings()
    async with tx() as conn:
        n = await execute(
            conn,
            """update jobs set status='queued', locked_at=null, run_after=now(), last_error='stale heartbeat'
               where status='running' and heartbeat_at < now() - make_interval(secs => :stale)""",
            stale=s.job_stale_s,
        )
    if n:
        log.warning("requeued stale jobs", extra={"status": n})
        wake()
    return n


async def sweeper_loop(stop: asyncio.Event) -> None:
    while not stop.is_set():
        try:
            await sweep_once()
        except Exception:  # noqa: BLE001
            log.exception("sweeper error")
        try:
            await asyncio.wait_for(stop.wait(), timeout=10)
        except TimeoutError:
            pass


class Worker:
    def __init__(self) -> None:
        self.stop = asyncio.Event()
        self.tasks: list[asyncio.Task] = []

    def start(self) -> None:
        s = get_settings()
        self.tasks = [asyncio.create_task(worker_loop(i, self.stop)) for i in range(s.worker_concurrency)]
        self.tasks.append(asyncio.create_task(sweeper_loop(self.stop)))

    async def shutdown(self) -> None:
        self.stop.set()
        wake()
        for t in self.tasks:
            t.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)
