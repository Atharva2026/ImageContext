"""Supabase-mode auth: the backend accepts Supabase access tokens and nothing weaker."""

import time

import jwt
import pytest

from app.core.config import get_settings

SECRET = "test-supabase-jwt-secret-at-least-32-bytes-long"
USER = "00000000-0000-4000-8000-0000000000e1"


@pytest.fixture
def supabase_mode():
    s = get_settings()
    saved = (s.auth_mode, s.supabase_jwt_secret)
    s.auth_mode, s.supabase_jwt_secret = "supabase", SECRET
    yield
    s.auth_mode, s.supabase_jwt_secret = saved


def token(sub=USER, aud="authenticated", exp_in=3600):
    now = int(time.time())
    return jwt.encode({"sub": sub, "aud": aud, "iat": now, "exp": now + exp_in}, SECRET, algorithm="HS256")


async def test_valid_supabase_token_is_accepted(client, supabase_mode):
    r = await client.get("/api/v1/usage", headers={"Authorization": f"Bearer {token()}"})
    assert r.status_code == 200
    created = await client.post(
        "/api/v1/projects", json={"name": "mine"}, headers={"Authorization": f"Bearer {token()}"}
    )
    assert created.status_code in (200, 201)
    other = await client.get(
        "/api/v1/projects",
        headers={"Authorization": f"Bearer {token(sub='00000000-0000-4000-8000-0000000000e2')}"},
    )
    assert all(p["name"] != "mine" for p in other.json())


@pytest.mark.parametrize(
    "bad",
    [
        token(exp_in=-60),
        token(aud="anon"),
        jwt.encode({"sub": USER, "aud": "authenticated"}, "wrong" * 8, "HS256"),
    ],
)
async def test_bad_tokens_are_rejected(client, supabase_mode, bad):
    r = await client.get("/api/v1/usage", headers={"Authorization": f"Bearer {bad}"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "UNAUTHORIZED"


async def test_dev_user_header_is_ignored_in_supabase_mode(client, supabase_mode):
    r = await client.get("/api/v1/usage", headers={"X-Dev-User": USER})
    assert r.status_code == 401
