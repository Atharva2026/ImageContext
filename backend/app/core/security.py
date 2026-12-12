"""Authentication (blueprint §4, §14).

- Supabase mode: the SPA sends its Supabase JWT; we verify it (HS256 legacy secret, or the project's JWKS).
- Personal access tokens ("ick_…") for the MCP server: only their sha256 is stored.
- Dev mode (never in prod): a fixed local user; `X-Dev-User: <uuid>` simulates a second user in tests.
Every query also filters by owner_id; RLS in Postgres is the second wall.
"""

from __future__ import annotations

import hashlib
import secrets
import time
import uuid
from collections import defaultdict, deque
from dataclasses import dataclass
from functools import lru_cache

import jwt
from fastapi import Request

from app.core.config import get_settings
from app.core.errors import AppError
from app.db.session import execute, fetch_one, tx

TOKEN_PREFIX = "ick_"


@dataclass(frozen=True)
class Principal:
    user_id: str
    via: str  # jwt | token | dev


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_token() -> tuple[str, str]:
    secret = TOKEN_PREFIX + secrets.token_urlsafe(32)
    return secret, secret[: len(TOKEN_PREFIX) + 6]


@lru_cache
def _jwks_client(url: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(url, cache_keys=True)


def verify_jwt(token: str) -> str:
    s = get_settings()
    try:
        if s.supabase_jwt_secret:
            claims = jwt.decode(token, s.supabase_jwt_secret, algorithms=["HS256"], audience=s.jwt_audience)
        else:
            if not s.supabase_url:
                raise AppError("AUTH_MISCONFIGURED", "Server auth is not configured.", 500)
            key = _jwks_client(
                f"{s.supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json"
            ).get_signing_key_from_jwt(token)
            claims = jwt.decode(token, key.key, algorithms=["RS256", "ES256"], audience=s.jwt_audience)
    except AppError:
        raise
    except jwt.PyJWTError:
        raise AppError("UNAUTHORIZED", "Your session has expired. Sign in again.", 401) from None
    sub = claims.get("sub")
    if not sub:
        raise AppError("UNAUTHORIZED", "Invalid token.", 401)
    return str(sub)


_known_profiles: set[str] = set()


async def ensure_profile(user_id: str) -> None:
    if user_id in _known_profiles:
        return
    async with tx() as conn:
        await execute(
            conn,
            "insert into profiles (id, daily_quota) values (:id, :q) on conflict (id) do nothing",
            id=user_id,
            q=get_settings().default_daily_quota,
        )
    _known_profiles.add(user_id)


async def authenticate(authorization: str | None, dev_user: str | None) -> Principal:
    s = get_settings()
    token = (
        authorization[7:].strip() if authorization and authorization.lower().startswith("bearer ") else None
    )
    if token and token.startswith(TOKEN_PREFIX):
        async with tx() as conn:
            row = await fetch_one(
                conn,
                "update api_tokens set last_used_at=now() where token_hash=:h returning owner_id",
                h=hash_token(token),
            )
        if not row:
            raise AppError("UNAUTHORIZED", "This API token is not valid.", 401)
        return Principal(str(row["owner_id"]), "token")
    if s.auth_mode == "local":
        if not token:
            raise AppError("UNAUTHORIZED", "Sign in to continue.", 401)
        from app.services.accounts import verify_session

        return Principal(await verify_session(token), "jwt")
    if s.auth_mode == "supabase":
        if not token:
            raise AppError("UNAUTHORIZED", "Sign in to continue.", 401)
        user_id = verify_jwt(token)
        await ensure_profile(user_id)
        return Principal(user_id, "jwt")
    if s.env == "prod":
        raise AppError("AUTH_MISCONFIGURED", "Dev auth is disabled in production.", 500)
    user_id = s.dev_user_id
    if dev_user:
        try:
            user_id = str(uuid.UUID(dev_user))
        except ValueError:
            raise AppError("UNAUTHORIZED", "X-Dev-User must be a UUID.", 401) from None
    await ensure_profile(user_id)
    return Principal(user_id, "dev")


async def current_user(request: Request) -> Principal:
    return await authenticate(request.headers.get("authorization"), request.headers.get("x-dev-user"))


class RateLimiter:
    """Per-IP sliding window (blueprint §14). In-memory: one API process; use the DB or a proxy when scaled out."""

    def __init__(self) -> None:
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, limit: int, window_s: float = 60) -> bool:
        now = time.monotonic()
        q = self.hits[key]
        while q and now - q[0] > window_s:
            q.popleft()
        if len(q) >= limit:
            return False
        q.append(now)
        return True


limiter = RateLimiter()
