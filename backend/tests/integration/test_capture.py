"""Analyse a web page from its URL. The browser is replaced by a function returning a fixed PNG."""

import pytest

from app.core.config import get_settings
from app.services import capture
from app.services.capture import Blocked, check_url, resolve_public
from tests.conftest import ROOT, as_user, drain

USER = "00000000-0000-4000-8000-0000000000e4"
H = as_user(USER)


@pytest.fixture
def enabled(monkeypatch):
    monkeypatch.setattr(get_settings(), "url_capture_enabled", True)
    seen: list[str] = []

    async def fake(url: str):
        seen.append(url)
        return (ROOT / "samples" / "travel-dashboard.png").read_bytes(), "Trips · Wayfare"

    monkeypatch.setattr(capture, "capturer", fake)

    async def public(host: str):
        if host.endswith(".internal-test"):
            raise Blocked("private")

    monkeypatch.setattr(capture, "resolve_public", public)
    return seen


async def test_disabled_by_default(client):
    r = await client.post("/api/v1/images/from-url", json={"url": "https://example.com"}, headers=H)
    assert r.status_code == 403 and r.json()["error"]["code"] == "URL_CAPTURE_DISABLED"


async def test_capture_then_analyse(client, enabled):
    r = await client.post("/api/v1/images/from-url", json={"url": "wayfare.example/trips"}, headers=H)
    assert r.status_code == 201, r.text
    img = r.json()
    assert enabled == ["https://wayfare.example/trips"]
    assert img["sourceUrl"] == "https://wayfare.example/trips" and img["filename"] == "trips---wayfare.png"
    a = (await client.post("/api/v1/analyses", json={"image_id": img["id"]}, headers=H)).json()
    await drain()
    got = (await client.get(f"/api/v1/analyses/{a['analysis_id']}", headers=H)).json()
    assert got["status"] == "succeeded" and got["mode"] == "ui"


@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.com/x",
        "file:///etc/passwd",
        "http://user:pw@example.com",
        "http://example.com:8080",
        "http://127.0.0.1",
        "http://10.0.0.5/admin",
        "http://169.254.169.254/latest/meta-data",
        "http://[::1]/",
        "http://localhost",
        "http://printer.local",
    ],
)
def test_static_url_checks(url):
    with pytest.raises(Blocked):
        check_url(url)


async def test_blocked_urls_never_reach_the_browser(client, enabled):
    for url in ["http://127.0.0.1:80", "https://db.internal-test"]:
        r = await client.post("/api/v1/images/from-url", json={"url": url}, headers=H)
        assert r.status_code == 422 and r.json()["error"]["code"] == "URL_NOT_ALLOWED", url
    assert enabled == []


async def test_dns_check_rejects_private_answers():
    with pytest.raises(Blocked):
        await resolve_public("localhost")
