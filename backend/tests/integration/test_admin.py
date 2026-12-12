"""Admin overview: hidden from everyone not in ADMIN_USER_IDS, and the numbers add up."""

import json

import pytest

from app.core.config import get_settings
from app.services import admin
from tests.conftest import as_user, drain, upload

ADMIN = "00000000-0000-4000-8000-0000000000ad"
USER = "00000000-0000-4000-8000-0000000000ae"


@pytest.fixture
def admins(monkeypatch, tmp_path):
    monkeypatch.setattr(get_settings(), "admin_user_ids", f" {ADMIN} , someone-else")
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
    monkeypatch.setattr(get_settings(), "evals_reports_dir", str(reports))
    return reports


async def test_admin_is_hidden_from_others(client, admins):
    r = await client.get("/api/v1/admin/overview", headers=as_user(USER))
    assert r.status_code == 404
    assert (await client.get("/api/v1/usage", headers=as_user(USER))).json()["isAdmin"] is False
    assert (await client.get("/api/v1/usage", headers=as_user(ADMIN))).json()["isAdmin"] is True


async def test_admin_overview(client, admins):
    img = await upload(client, "revenue-chart", USER)
    await client.post("/api/v1/analyses", json={"image_id": img["id"]}, headers=as_user(USER))
    await drain()
    r = await client.get("/api/v1/admin/overview?days=7", headers=as_user(ADMIN))
    assert r.status_code == 200, r.text
    o = r.json()
    assert o["days"] == 7 and o["totals"]["analyses"] >= 1 and o["totals"]["costUsd"] > 0
    me = next(u for u in o["users"] if u["id"] == USER)
    assert me["analyses"] == 1 and me["costUsd"] > 0
    assert any(p["promptVersion"] == get_settings().prompt_version for p in o["prompts"])
    assert sum(d["analyses"] for d in o["daily"]) == o["totals"]["analyses"]
    assert [e["file"] for e in o["evals"]] == ["20261201-000000-fake-v3.json"]
    assert o["evals"][0]["metrics"] == {"element_recall": 0.5}
    assert (await client.get("/api/v1/admin/overview?days=0", headers=as_user(ADMIN))).status_code == 422


def test_eval_history_without_folder(monkeypatch):
    monkeypatch.setattr(get_settings(), "evals_reports_dir", "/does/not/exist")
    assert admin.eval_history() == []
