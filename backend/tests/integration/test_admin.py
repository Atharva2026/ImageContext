"""Admin overview: only for signed-in users listed in ADMIN_USER_IDS. Dev mode and API tokens never qualify."""

import json
import time

import jwt
import pytest

from app.core.config import get_settings
from app.services import admin
from tests.conftest import SAMPLES, as_user, drain

SECRET = "test-supabase-jwt-secret-at-least-32-bytes-long"
ADMIN = "00000000-0000-4000-8000-0000000000ad"
USER = "00000000-0000-4000-8000-0000000000ae"


def signed_in(sub: str) -> dict:
    now = int(time.time())
    tok = jwt.encode(
        {"sub": sub, "aud": "authenticated", "iat": now, "exp": now + 600}, SECRET, algorithm="HS256"
    )
    return {"Authorization": f"Bearer {tok}"}


@pytest.fixture
def admins(monkeypatch, tmp_path):
    s = get_settings()
    monkeypatch.setattr(s, "admin_user_ids", f" {ADMIN} , someone-else")
    reports = tmp_path / "reports"
    reports.mkdir()
    (reports / "20261201-000000-fake-v3.json").write_text(
        json.dumps(
            {
                "meta": {
                    "timestamp": "20261201-000000",
                    "provider": "fake",
                    "model": "m",
                    "prompt_version": "v3",
                },
                "summary": {"images": 12, "element_recall": 0.5, "injection_resisted": "2/2", "note": "text"},
            }
        )
    )
    (reports / "broken.json").write_text("{nope")
    monkeypatch.setattr(s, "evals_reports_dir", str(reports))
    return reports


@pytest.fixture
def supabase_mode(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "auth_mode", "supabase")
    monkeypatch.setattr(s, "supabase_jwt_secret", SECRET)


async def test_dev_mode_never_grants_admin(client, admins):
    # Even when the dev user is listed, dev mode means anyone can be that user.
    get_settings().admin_user_ids += f",{get_settings().dev_user_id}"
    for h in ({}, as_user(ADMIN)):
        assert (await client.get("/api/v1/admin/overview", headers=h)).status_code == 404
        assert (await client.get("/api/v1/usage", headers=h)).json()["isAdmin"] is False


async def test_api_tokens_never_grant_admin(client, admins, supabase_mode):
    tok = (await client.post("/api/v1/tokens", json={"label": "mcp"}, headers=signed_in(ADMIN))).json()[
        "secret"
    ]
    h = {"Authorization": f"Bearer {tok}"}
    assert (await client.get("/api/v1/admin/overview", headers=h)).status_code == 404
    assert (await client.get("/api/v1/usage", headers=h)).json()["isAdmin"] is False


async def test_only_listed_signed_in_users_see_admin(client, admins, supabase_mode):
    assert (await client.get("/api/v1/admin/overview", headers=signed_in(USER))).status_code == 404
    assert (await client.get("/api/v1/usage", headers=signed_in(USER))).json()["isAdmin"] is False
    assert (await client.get("/api/v1/usage", headers=signed_in(ADMIN))).json()["isAdmin"] is True
    assert (await client.get("/api/v1/admin/overview")).status_code == 401


async def test_admin_overview(client, admins, supabase_mode):
    png = (SAMPLES / "revenue-chart.png").read_bytes()
    img = (
        await client.post("/api/v1/images", files={"file": ("chart.png", png)}, headers=signed_in(USER))
    ).json()
    await client.post("/api/v1/analyses", json={"image_id": img["id"]}, headers=signed_in(USER))
    await drain()
    r = await client.get("/api/v1/admin/overview?days=7", headers=signed_in(ADMIN))
    assert r.status_code == 200, r.text
    o = r.json()
    assert o["days"] == 7 and o["totals"]["analyses"] >= 1 and o["totals"]["costUsd"] > 0
    me = next(u for u in o["users"] if u["id"] == USER)
    assert me["analyses"] == 1 and me["costUsd"] > 0
    assert any(p["promptVersion"] == get_settings().prompt_version for p in o["prompts"])
    assert sum(d["analyses"] for d in o["daily"]) == o["totals"]["analyses"]
    assert [e["file"] for e in o["evals"]] == ["20261201-000000-fake-v3.json"]
    assert o["evals"][0]["metrics"] == {"element_recall": 0.5}
    assert (await client.get("/api/v1/admin/overview?days=0", headers=signed_in(ADMIN))).status_code == 422


def test_eval_history_without_folder(monkeypatch):
    monkeypatch.setattr(get_settings(), "evals_reports_dir", "/does/not/exist")
    assert admin.eval_history() == []
