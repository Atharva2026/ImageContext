"""Built-in accounts for AUTH_MODE=local: sign up and sign in with an email and password.

- Passwords are hashed with scrypt (stdlib), a random 16-byte salt each, compared in constant time.
- A session is a JWT signed with a key derived from SIGNING_SECRET. It carries the account's token_version,
  so bumping that number (or deleting the account) ends every session at once.
- Five wrong passwords in a row lock the account for 15 minutes. Unknown emails take as long as known ones
  and get the same message, so sign-in does not reveal which emails have accounts.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import time
import uuid

import jwt

from app.core.config import get_settings
from app.core.errors import AppError
from app.db.session import execute, fetch_one, tx

N, R, P = 2**14, 8, 1
SESSION_DAYS = 14
ISSUER, AUDIENCE = "imagecontext", "imagecontext-session"
MAX_FAILS, LOCK_MINUTES = 5, 15
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    h = hashlib.scrypt(password.encode(), salt=salt, n=N, r=R, p=P, dklen=32)
    b = lambda x: base64.b64encode(x).decode()  # noqa: E731
    return f"scrypt${N}${R}${P}${b(salt)}${b(h)}"


def check_password(password: str, stored: str) -> bool:
    try:
        _, n, r, p, salt, want = stored.split("$")
        got = hashlib.scrypt(
            password.encode(), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p), dklen=32
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(got, base64.b64decode(want))


_DUMMY = hash_password(secrets.token_urlsafe(16))  # for unknown emails, so timing matches


def _key() -> bytes:
    return hashlib.sha256(("session:" + get_settings().signing_secret).encode()).digest()


def issue_session(user_id: str, version: int) -> str:
    now = int(time.time())
    claims = {
        "sub": user_id,
        "ver": version,
        "iat": now,
        "exp": now + SESSION_DAYS * 86400,
        "iss": ISSUER,
        "aud": AUDIENCE,
    }
    return jwt.encode(claims, _key(), algorithm="HS256")


async def verify_session(token: str) -> str:
    """Returns the user id, or raises 401."""
    try:
        claims = jwt.decode(token, _key(), algorithms=["HS256"], audience=AUDIENCE, issuer=ISSUER)
    except jwt.PyJWTError:
        raise AppError("UNAUTHORIZED", "Your session has ended. Sign in again.", 401) from None
    async with tx() as conn:
        row = await fetch_one(
            conn, "select token_version from accounts where id = cast(:id as uuid)", id=str(claims.get("sub"))
        )
    if not row or row["token_version"] != claims.get("ver"):
        raise AppError("UNAUTHORIZED", "Your session has ended. Sign in again.", 401)
    return str(claims["sub"])


def _clean(email: str, password: str) -> str:
    email = email.strip().lower()
    if not EMAIL.match(email) or len(email) > 254:
        raise AppError("INVALID_EMAIL", "Enter a valid email address.", 422)
    if not 8 <= len(password) <= 200:
        raise AppError("WEAK_PASSWORD", "Use a password of at least 8 characters.", 422)
    return email


def _out(user_id: str, email: str, version: int) -> dict:
    return {"token": issue_session(user_id, version), "user": {"id": user_id, "email": email}}


async def sign_up(email: str, password: str) -> dict:
    s = get_settings()
    if not s.local_signup:
        raise AppError(
            "SIGNUP_CLOSED", "New accounts are turned off on this server. Ask its owner for one.", 403
        )
    email = _clean(email, password)
    user_id = str(uuid.uuid4())
    hashed = hash_password(password)
    async with tx() as conn:
        taken = await fetch_one(conn, "select 1 from accounts where email = :e", e=email)
        if taken:
            raise AppError("EMAIL_TAKEN", "That email already has an account. Sign in instead.", 409)
        await execute(
            conn,
            "insert into profiles (id, daily_quota) values (cast(:id as uuid), :q)",
            id=user_id,
            q=s.default_daily_quota,
        )
        await execute(
            conn,
            "insert into accounts (id, email, password_hash, last_login_at) values (cast(:id as uuid), :e, :h, now())",
            id=user_id,
            e=email,
            h=hashed,
        )
    return _out(user_id, email, 1)


async def sign_in(email: str, password: str) -> dict:
    email = email.strip().lower()
    wrong = AppError("BAD_CREDENTIALS", "That email and password don't match.", 401)
    async with tx() as conn:
        row = await fetch_one(
            conn,
            """select id, email, password_hash, token_version, failed_attempts,
                      locked_until > now() as locked,
                      ceil(extract(epoch from locked_until - now()) / 60) as minutes
               from accounts where email = :e""",
            e=email,
        )
    if not row:
        check_password(password, _DUMMY)
        raise wrong
    if row["locked"]:
        raise AppError(
            "ACCOUNT_LOCKED",
            f"Too many wrong passwords. Try again in {int(row['minutes'] or 1)} min.",
            429,
            True,
        )
    if not check_password(password, row["password_hash"]):
        async with tx() as conn:
            await execute(
                conn,
                """update accounts set failed_attempts = failed_attempts + 1,
                       locked_until = case when failed_attempts + 1 >= :max
                                           then now() + make_interval(mins => :mins) end
                   where id = :id""",
                id=row["id"],
                max=MAX_FAILS,
                mins=LOCK_MINUTES,
            )
        raise wrong
    async with tx() as conn:
        await execute(
            conn,
            "update accounts set failed_attempts = 0, locked_until = null, last_login_at = now() where id = :id",
            id=row["id"],
        )
    return _out(str(row["id"]), row["email"], row["token_version"])


async def me(user_id: str) -> dict:
    async with tx() as conn:
        row = await fetch_one(conn, "select email from accounts where id = cast(:id as uuid)", id=user_id)
    return {"id": user_id, "email": row["email"] if row else None}


async def sign_out_everywhere(user_id: str) -> None:
    async with tx() as conn:
        await execute(
            conn,
            "update accounts set token_version = token_version + 1 where id = cast(:id as uuid)",
            id=user_id,
        )
