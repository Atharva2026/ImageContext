"""Operator view: usage and cost per user, failure rates, how each prompt version and model performs, and
the eval history. Only for ids in ADMIN_USER_IDS who signed in for real; everyone else gets a 404, so the route
does not advertise itself.

Dev mode never grants admin: there, every visitor is the same dev user (and can claim any id with X-Dev-User),
so listing that user would make the page public. API tokens never grant admin either: a leaked MCP token
should not open the operator view."""

from __future__ import annotations

import json
from pathlib import Path

from app.core.config import get_settings
from app.core.errors import NotFound
from app.core.security import Principal
from app.db.session import fetch_all, fetch_one, tx

BACKEND = Path(__file__).resolve().parents[2]


def is_admin(user: Principal) -> bool:
    if user.via != "jwt":
        return False
    ids = {i.strip() for i in get_settings().admin_user_ids.split(",") if i.strip()}
    return user.user_id in ids


def require_admin(user: Principal) -> None:
    if not is_admin(user):
        raise NotFound("Page")


def _f(v) -> float:
    return round(float(v or 0), 6)


def _rate(n, d) -> float | None:
    return round(n / d, 4) if d else None


async def overview(user: Principal, days: int) -> dict:
    require_admin(user)
    p = {"d": days}
    since = "now() - make_interval(days => :d)"
    async with tx() as conn:
        totals = await fetch_one(
            conn,
            f"""select count(*) as analyses,
                       count(*) filter (where status = 'failed') as failed,
                       count(*) filter (where status = 'partial') as partial,
                       count(*) filter (where cached_from is not null) as cached,
                       count(distinct owner_id) as users,
                       percentile_cont(0.5) within group (order by latency_ms)
                         filter (where status in ('succeeded','partial') and cached_from is null) as p50,
                       percentile_cont(0.95) within group (order by latency_ms)
                         filter (where status in ('succeeded','partial') and cached_from is null) as p95
                from analyses where created_at > {since}""",
            **p,
        )
        cost = await fetch_one(
            conn,
            f"select coalesce(sum(cost_usd), 0) as c from usage_events where not refunded and created_at > {since}",
            **p,
        )
        daily = await fetch_all(
            conn,
            f"""select to_char(date_trunc('day', created_at), 'YYYY-MM-DD') as day,
                       count(*) as analyses, count(*) filter (where status = 'failed') as failed
                from analyses where created_at > {since} group by 1 order by 1""",
            **p,
        )
        daily_cost = await fetch_all(
            conn,
            f"""select to_char(date_trunc('day', created_at), 'YYYY-MM-DD') as day, sum(cost_usd) as cost
                from usage_events where not refunded and created_at > {since} group by 1""",
            **p,
        )
        users = await fetch_all(
            conn,
            f"""with a as (
                  select owner_id, count(*) as analyses, count(*) filter (where status = 'failed') as failed,
                         max(created_at) as last_at
                  from analyses where created_at > {since} group by owner_id),
                u as (
                  select owner_id, sum(cost_usd) as cost,
                         count(*) filter (where kind = 'chat') as chats,
                         count(*) filter (where kind in ('region', 'regenerate')) as edits
                  from usage_events where not refunded and created_at > {since} group by owner_id)
                select coalesce(a.owner_id, u.owner_id) as id, p.display_name, p.daily_quota,
                       coalesce(a.analyses, 0) as analyses, coalesce(a.failed, 0) as failed,
                       coalesce(u.cost, 0) as cost, coalesce(u.chats, 0) as chats, coalesce(u.edits, 0) as edits,
                       a.last_at
                from a full join u on u.owner_id = a.owner_id
                left join profiles p on p.id = coalesce(a.owner_id, u.owner_id)
                order by cost desc, analyses desc limit 50""",
            **p,
        )
        prompts = await fetch_all(
            conn,
            f"""select prompt_version, coalesce(model, '—') as model, count(*) as analyses,
                       count(*) filter (where status = 'failed') as failed,
                       count(*) filter (where status = 'partial') as partial,
                       count(*) filter (where first_pass_valid) as first_pass,
                       count(*) filter (where first_pass_valid is not null) as judged,
                       avg(latency_ms) filter (where cached_from is null and status <> 'failed') as latency,
                       avg(cost_usd) filter (where cached_from is null) as cost,
                       avg(regen_count) as regens
                from analyses where created_at > {since}
                group by 1, 2 order by max(created_at) desc""",
            **p,
        )
        errors = await fetch_all(
            conn,
            f"""select error_code as code, count(*) as n, max(error_message) as example
                from analyses where status = 'failed' and created_at > {since}
                group by 1 order by n desc limit 10""",
            **p,
        )
        modes = await fetch_all(
            conn,
            f"""select coalesce(mode_detected, mode_requested) as mode, count(*) as n
                from analyses where created_at > {since} group by 1 order by n desc""",
            **p,
        )
    costs = {r["day"]: _f(r["cost"]) for r in daily_cost}
    n = totals["analyses"]
    return {
        "days": days,
        "totals": {
            "analyses": n,
            "users": totals["users"],
            "failureRate": _rate(totals["failed"], n),
            "partialRate": _rate(totals["partial"], n),
            "cacheHitRate": _rate(totals["cached"], n),
            "costUsd": _f(cost["c"]),
            "latencyP50Ms": int(totals["p50"] or 0),
            "latencyP95Ms": int(totals["p95"] or 0),
        },
        "daily": [
            {
                "day": r["day"],
                "analyses": r["analyses"],
                "failed": r["failed"],
                "costUsd": costs.get(r["day"], 0.0),
            }
            for r in daily
        ],
        "users": [
            {
                "id": str(r["id"]),
                "name": r["display_name"],
                "quota": r["daily_quota"],
                "analyses": r["analyses"],
                "failed": r["failed"],
                "chats": r["chats"],
                "edits": r["edits"],
                "costUsd": _f(r["cost"]),
                "lastAt": r["last_at"].isoformat() if r["last_at"] else None,
            }
            for r in users
        ],
        "prompts": [
            {
                "promptVersion": r["prompt_version"],
                "model": r["model"],
                "analyses": r["analyses"],
                "failureRate": _rate(r["failed"], r["analyses"]),
                "partialRate": _rate(r["partial"], r["analyses"]),
                "firstPassValid": _rate(r["first_pass"], r["judged"]),
                "avgLatencyMs": int(r["latency"] or 0),
                "avgCostUsd": _f(r["cost"]),
                "avgRegenerations": round(float(r["regens"] or 0), 2),
            }
            for r in prompts
        ],
        "errors": [
            {"code": r["code"] or "UNKNOWN", "count": r["n"], "example": r["example"]} for r in errors
        ],
        "modes": [{"mode": r["mode"], "count": r["n"]} for r in modes],
        "evals": eval_history(),
    }


def eval_history(limit: int = 30) -> list[dict]:
    """Summaries of the eval runs in evals/reports, newest first. Missing folder = no history."""
    folder = (BACKEND / get_settings().evals_reports_dir).resolve()
    out = []
    for f in sorted(folder.glob("*.json"), reverse=True)[:limit] if folder.is_dir() else []:
        try:
            d = json.loads(f.read_text())
            meta, s = d["meta"], d["summary"]
        except (ValueError, KeyError, OSError):
            continue
        out.append(
            {
                "file": f.name,
                "timestamp": meta.get("timestamp"),
                "provider": meta.get("provider"),
                "model": meta.get("model"),
                "promptVersion": meta.get("prompt_version"),
                "images": s.get("images"),
                "metrics": {k: v for k, v in s.items() if isinstance(v, (int, float)) and k != "images"},
                "injectionResisted": s.get("injection_resisted"),
            }
        )
    return out
