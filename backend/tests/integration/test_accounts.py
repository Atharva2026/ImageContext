"""Built-in accounts (AUTH_MODE=local)."""

import time

import jwt
import pytest

from app.core.config import get_settings
from app.services.accounts import check_password, hash_password, issue_session


@pytest.fixture
def local_mode(monkeypatch):
    monkeypatch.setattr(get_settings(), "auth_mode", "local")
    monkeypatch.setattr(get_settings(), "local_signup", True)


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def test_config_is_public(client, local_mode):
    assert (await client.get("/api/v1/auth/config")).json() == {"mode": "local", "signup": True}


async def test_signup_signin_and_isolation(client, local_mode):
    assert (await client.get("/api/v1/usage")).status_code == 401
    r = await client.post(
        "/api/v1/auth/signup", json={"email": " Mira@Example.com ", "password": "correct horse"}
    )
    assert r.status_code == 201, r.text
    mira = r.json()
    assert mira["user"]["email"] == "mira@example.com" and "password" not in r.text
    assert (await client.get("/api/v1/auth/me", headers=bearer(mira["token"]))).json()[
        "email"
    ] == "mira@example.com"
    p = await client.post("/api/v1/projects", json={"name": "Mira's"}, headers=bearer(mira["token"]))
    assert p.status_code in (200, 201)

    dup = await client.post(
        "/api/v1/auth/signup", json={"email": "mira@example.com", "password": "another one"}
    )
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "EMAIL_TAKEN"

    sam = (
        await client.post("/api/v1/auth/signup", json={"email": "sam@example.com", "password": "pass-word-1"})
    ).json()
    projects = (await client.get("/api/v1/projects", headers=bearer(sam["token"]))).json()
    assert all(x["name"] != "Mira's" for x in projects)

    again = await client.post(
        "/api/v1/auth/login", json={"email": "MIRA@example.com", "password": "correct horse"}
    )
    assert again.status_code == 200 and again.json()["user"]["id"] == mira["user"]["id"]


@pytest.mark.parametrize(
    "body,code",
    [
        ({"email": "not-an-email", "password": "longenough"}, "INVALID_EMAIL"),
        ({"email": "a@b.co", "password": "short"}, "WEAK_PASSWORD"),
    ],
)
async def test_signup_validation(client, local_mode, body, code):
    r = await client.post("/api/v1/auth/signup", json=body)
    assert r.status_code == 422 and r.json()["error"]["code"] == code


async def test_wrong_password_unknown_email_and_lockout(client, local_mode):
    await client.post("/api/v1/auth/signup", json={"email": "lock@example.com", "password": "right-password"})
    unknown = await client.post(
        "/api/v1/auth/login", json={"email": "nobody@example.com", "password": "whatever1"}
    )
    wrong = await client.post(
        "/api/v1/auth/login", json={"email": "lock@example.com", "password": "wrong-password"}
    )
    assert unknown.status_code == wrong.status_code == 401
    assert unknown.json()["error"]["message"] == wrong.json()["error"]["message"]  # no account enumeration
    for _ in range(4):
        await client.post(
            "/api/v1/auth/login", json={"email": "lock@example.com", "password": "wrong-password"}
        )
    locked = await client.post(
        "/api/v1/auth/login", json={"email": "lock@example.com", "password": "right-password"}
    )
    assert locked.status_code == 429 and locked.json()["error"]["code"] == "ACCOUNT_LOCKED"


async def test_sessions_are_checked(client, local_mode):
    acc = (
        await client.post("/api/v1/auth/signup", json={"email": "s@example.com", "password": "pass-word-1"})
    ).json()
    uid = acc["user"]["id"]
    now = int(time.time())
    forged = jwt.encode(
        {"sub": uid, "ver": 1, "exp": now + 60, "iss": "imagecontext", "aud": "imagecontext-session"},
        "a-wrong-key-that-is-long-enough-for-hs256!",
        algorithm="HS256",
    )
    expired = jwt.encode(
        {"sub": uid, "ver": 1, "exp": now - 60, "iss": "imagecontext", "aud": "imagecontext-session"},
        __import__("app.services.accounts", fromlist=["_key"])._key(),
        algorithm="HS256",
    )
    for bad in (forged, expired, "garbage", issue_session("00000000-0000-4000-8000-00000000dead", 1)):
        assert (await client.get("/api/v1/usage", headers=bearer(bad))).status_code == 401
    # X-Dev-User means nothing outside dev mode.
    assert (await client.get("/api/v1/usage", headers={"X-Dev-User": uid})).status_code == 401

    assert (await client.post("/api/v1/auth/logout-all", headers=bearer(acc["token"]))).status_code == 204
    assert (await client.get("/api/v1/usage", headers=bearer(acc["token"]))).status_code == 401


async def test_signup_can_be_closed(client, local_mode, monkeypatch):
    monkeypatch.setattr(get_settings(), "local_signup", False)
    assert (await client.get("/api/v1/auth/config")).json()["signup"] is False
    r = await client.post(
        "/api/v1/auth/signup", json={"email": "late@example.com", "password": "pass-word-1"}
    )
    assert r.status_code == 403 and r.json()["error"]["code"] == "SIGNUP_CLOSED"


async def test_auth_routes_off_in_other_modes(client):
    r = await client.post("/api/v1/auth/login", json={"email": "a@b.co", "password": "x"})
    assert r.status_code == 404


def test_password_hashing():
    h = hash_password("hunter22")
    assert h.startswith("scrypt$") and "hunter22" not in h and h != hash_password("hunter22")
    assert (
        check_password("hunter22", h)
        and not check_password("hunter23", h)
        and not check_password("x", "junk")
    )
