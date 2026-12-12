"""Per-user daily quota and today's usage (blueprint §14, §15). Failed runs and cache hits are refunded."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.core.errors import AppError
from app.db.session import fetch_one, tx

TODAY = "created_at >= date_trunc('day', now() at time zone 'utc') at time zone 'utc'"


async def remaining(conn, owner: str) -> tuple[int, int]:
    """(analyses left today, daily quota)."""
    row = await fetch_one(
        conn,
        f"""
        select p.daily_quota,
               (select count(*) from usage_events where owner_id=:o and kind='analysis' and not refunded and {TODAY}) as used
        from profiles p where p.id = :o
        """,
        o=owner,
    )
    if not row:
        return 0, 0
    return max(0, row["daily_quota"] - row["used"]), row["daily_quota"]


async def check_quota(conn, owner: str) -> None:
    row = await fetch_one(
        conn,
        f"""
        select p.daily_quota,
               (select count(*) from usage_events where owner_id=:o and kind='analysis' and not refunded and {TODAY}) as used
        from profiles p where p.id = :o
        """,
        o=owner,
    )
    if row and row["used"] >= row["daily_quota"]:
        raise AppError("QUOTA_EXCEEDED", f"You have used all {row['daily_quota']} analyses for today.", 429)


async def today(owner: str) -> dict:
    async with tx() as conn:
        row = await fetch_one(
            conn,
            f"""
            select p.daily_quota,
              (select count(*) from usage_events where owner_id=:o and kind='analysis' and not refunded and {TODAY}) as used,
              (select coalesce(sum(input_tokens + output_tokens), 0) from usage_events where owner_id=:o and {TODAY}) as tokens,
              (select coalesce(sum(cost_usd), 0) from usage_events where owner_id=:o and {TODAY}) as cost
            from profiles p where p.id = :o
            """,
            o=owner,
        )
    now = datetime.now(UTC)
    resets = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return {
        "analysesToday": int(row["used"]) if row else 0,
        "dailyQuota": int(row["daily_quota"]) if row else 0,
        "tokensToday": int(row["tokens"]) if row else 0,
        "costTodayUsd": round(float(row["cost"]), 6) if row else 0.0,
        "resetsAt": resets.isoformat().replace("+00:00", "Z"),
    }


async def stats(owner: str) -> dict:
    """The small admin view (blueprint §15): success rate, p50/p95 latency, cost per day, top errors."""
    async with tx() as conn:
        row = await fetch_one(
            conn,
            """
            select count(*) as total,
                   count(*) filter (where status='succeeded') as succeeded,
                   count(*) filter (where status='partial') as partial,
                   count(*) filter (where status='failed') as failed,
                   count(*) filter (where first_pass_valid) as first_pass_valid,
                   count(*) filter (where first_pass_valid is not null) as validated,
                   percentile_cont(0.5) within group (order by latency_ms) filter (where status in ('succeeded','partial')) as p50,
                   percentile_cont(0.95) within group (order by latency_ms) filter (where status in ('succeeded','partial')) as p95
            from analyses where owner_id=:o and status in ('succeeded','partial','failed')
            """,
            o=owner,
        )
        from app.db.session import fetch_all

        per_day = await fetch_all(
            conn,
            """select to_char(date_trunc('day', created_at), 'YYYY-MM-DD') as day, sum(cost_usd)::float as cost, count(*) as calls
               from usage_events where owner_id=:o group by 1 order by 1 desc limit 14""",
            o=owner,
        )
        errors = await fetch_all(
            conn,
            "select error_code as code, count(*) as n from analyses where owner_id=:o and error_code is not null group by 1 order by 2 desc limit 5",
            o=owner,
        )
    total = row["total"] if row else 0
    return {
        "total": total,
        "successRate": round(row["succeeded"] / total, 3) if total else None,
        "partial": row["partial"] if row else 0,
        "failed": row["failed"] if row else 0,
        "schemaValidFirstPass": round(row["first_pass_valid"] / row["validated"], 3)
        if row and row["validated"]
        else None,
        "latencyP50Ms": round(row["p50"]) if row and row["p50"] is not None else None,
        "latencyP95Ms": round(row["p95"]) if row and row["p95"] is not None else None,
        "costPerDay": per_day,
        "topErrors": errors,
    }
