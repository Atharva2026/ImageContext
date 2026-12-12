"""End-to-end through the API with the database, the queue and the FakeProvider."""

import json

from app.providers.base import ProviderError
from tests.conftest import SAMPLES, USER_A, USER_B, analyse, as_user, drain, upload

A = as_user(USER_A)
B = as_user(USER_B)


async def test_full_pipeline_matches_recording(client):
    a = await analyse(client, "travel-dashboard")
    assert a["status"] == "succeeded" and a["mode"] == "ui" and a["routeConfidence"] == 0.94
    assert [s["name"] for s in a["stages"]] == [
        "Ingest",
        "Sanitise",
        "Cache",
        "Route",
        "Palette",
        "Extract",
        "Validate",
        "Verify",
        "Render",
        "Persist",
    ]
    els = {e["id"]: e for e in a["elements"]}
    assert els["el_6"]["label"] == "Book flight" and els["el_5"]["layer"] == "unsure"
    assert a["uncertain"][0] == {
        "refId": "el_5",
        "firstReading": "Bali, Indon…",
        "reRead": "Bali, Indonesia",
        "note": "Text is truncated by the card width.",
    }
    assert a["palette"] and a["palette"][0]["hex"].startswith("#")
    assert a["version"] == 1 and a["tokens"] > 0 and a["image"]["exifStripped"]
    img = await client.get(a["image"]["url"].replace("http://localhost:8000", ""))
    assert img.status_code == 200 and img.headers["content-type"] == "image/png"


async def test_events_stream_replays_and_finishes(client):
    a = await analyse(client, "login-screen")
    r = await client.get(f"/api/v1/analyses/{a['id']}/events", headers=A)
    events = [line[7:] for line in r.text.splitlines() if line.startswith("event: ")]
    assert events[0] == "status" and events[-1] == "done" and events.count("element") == 10
    r = await client.get(f"/api/v1/analyses/{a['id']}/events", headers={**A, "Last-Event-ID": "999999999"})
    assert "event: done" in r.text


async def test_two_users_cannot_see_each_others_data(client):
    a = await analyse(client, "network-diagram", user=USER_A)
    for path in (
        f"/api/v1/analyses/{a['id']}",
        f"/api/v1/analyses/{a['id']}/export?format=md",
        f"/api/v1/analyses/{a['id']}/versions",
    ):
        r = await client.get(path, headers=B)
        assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"
    r = await client.patch(f"/api/v1/analyses/{a['id']}/blocks/summary", json={"content": "x"}, headers=B)
    assert r.status_code == 404
    r = await client.post("/api/v1/analyses", json={"image_id": a["imageId"], "mode": "auto"}, headers=B)
    assert r.status_code == 404
    assert (await client.get("/api/v1/search?q=balancer", headers=B)).json() == []
    assert (await client.get("/api/v1/search?q=balancer", headers=A)).json()
    assert all(x["id"] != a["id"] for x in (await client.get("/api/v1/analyses", headers=B)).json()["items"])
    r = await client.delete(f"/api/v1/images/{a['imageId']}", headers=B)
    assert r.status_code == 404


async def test_repair_retry_then_success(client, fresh_provider):
    good = json.loads((SAMPLES.parent / "tests/fixtures/recorded/login-screen.json").read_text())["extract"][
        "ui"
    ]
    bad = {
        **good,
        "payload": {
            **good["payload"],
            "components": [{**good["payload"]["components"][0], "box_2d": [900, 0, 100, 10]}],
        },
    }
    fresh_provider.scripted["extract"] = [{"parsed": bad}, {"parsed": good}]
    a = await analyse(client, "login-screen", user="00000000-0000-4000-8000-0000000000c1", mode="ui")
    assert a["status"] == "succeeded" and a["attempts"] == 2
    assert any(s["name"] == "Validate" and "repair" in s["detail"] for s in a["stages"])
    assert fresh_provider.calls.count("extract") == 2


async def test_invalid_twice_is_saved_as_partial(client, fresh_provider):
    fresh_provider.scripted["extract"] = [
        {"raw": "{not json"},
        {"parsed": {"summary": "Only a summary", "payload": {}}},
    ]
    a = await analyse(client, "login-screen", user="00000000-0000-4000-8000-0000000000c2", mode="ui")
    assert a["status"] == "partial" and a["error"]["code"] == "SCHEMA_INVALID"
    assert a["summary"] == "Only a summary"


async def test_provider_busy_requeues_then_fails_and_refunds(client, fresh_provider, monkeypatch):
    from app.db.session import fetch_one, tx
    from app.worker import queue

    user = "00000000-0000-4000-8000-0000000000c3"
    fresh_provider.fail_with = ProviderError("busy", status=503, retryable=True)
    monkeypatch.setattr("app.providers.base.asyncio.sleep", _no_sleep)
    img = await upload(client, "revenue-chart", user)
    r = await client.post(
        "/api/v1/analyses", json={"image_id": img["id"], "mode": "chart"}, headers=as_user(user)
    )
    aid = r.json()["analysis_id"]
    assert await drain() == 1
    async with tx() as conn:
        job = await fetch_one(
            conn, "select status, attempts, run_after > now() as later from jobs where analysis_id=:a", a=aid
        )
    assert job["status"] == "queued" and job["later"]
    for _ in range(2):  # run the remaining attempts now
        async with tx() as conn:
            await conn.exec_driver_sql(f"update jobs set run_after = now() where analysis_id = '{aid}'")
        await drain()
    a = (await client.get(f"/api/v1/analyses/{aid}", headers=as_user(user))).json()
    assert (
        a["status"] == "failed" and a["error"]["code"] == "PROVIDER_UNAVAILABLE" and a["error"]["retryable"]
    )
    usage = (await client.get("/api/v1/usage", headers=as_user(user))).json()
    assert usage["analysesToday"] == 0  # refunded
    fresh_provider.fail_with = None
    r = await client.post(f"/api/v1/analyses/{aid}/retry", headers=as_user(user))
    assert r.status_code == 202
    await drain()
    assert (await client.get(f"/api/v1/analyses/{aid}", headers=as_user(user))).json()[
        "status"
    ] == "succeeded"
    _ = queue


async def _no_sleep(*_):
    return None


async def test_stale_heartbeat_is_requeued(client):
    from app.db.session import fetch_one, tx
    from app.worker.queue import claim, sweep_once

    user = "00000000-0000-4000-8000-0000000000c4"
    img = await upload(client, "network-diagram", user)
    r = await client.post("/api/v1/analyses", json={"image_id": img["id"]}, headers=as_user(user))
    job = await claim()  # a worker claims it, then "dies"
    assert job is not None
    async with tx() as conn:
        await conn.exec_driver_sql(
            f"update jobs set heartbeat_at = now() - interval '5 minutes' where id = '{job['id']}'"
        )
    assert await sweep_once() == 1
    await drain()
    async with tx() as conn:
        row = await fetch_one(conn, "select status from analyses where id = :a", a=r.json()["analysis_id"])
    assert row["status"] == "succeeded"


async def test_cache_hit_reuses_and_does_not_count(client, fresh_provider):
    user = "00000000-0000-4000-8000-0000000000c5"
    first = await analyse(client, "handwritten-notes", user=user)
    calls = len(fresh_provider.calls)
    second = await analyse(client, "handwritten-notes", user=user)
    assert second["status"] == "succeeded" and second["cachedFrom"] == first["id"]
    assert len(fresh_provider.calls) == calls  # no model call
    assert any(s["name"] == "Cache" and s["detail"].startswith("hit") for s in second["stages"])
    assert (await client.get("/api/v1/usage", headers=as_user(user))).json()["analysesToday"] == 1


async def test_quota_is_enforced(client):
    from app.db.session import tx

    user = "00000000-0000-4000-8000-0000000000c6"
    img = await upload(client, "login-screen", user)
    async with tx() as conn:
        await conn.exec_driver_sql(f"update profiles set daily_quota = 1 where id = '{user}'")
    assert (
        await client.post("/api/v1/analyses", json={"image_id": img["id"]}, headers=as_user(user))
    ).status_code == 202
    r = await client.post("/api/v1/analyses", json={"image_id": img["id"]}, headers=as_user(user))
    assert r.status_code == 429 and r.json()["error"] == {
        "code": "QUOTA_EXCEEDED",
        "message": "You have used all 1 analyses for today.",
        "retryable": False,
    }
    await drain()


async def test_upload_dedup_near_duplicate_and_errors(client):
    import io

    from PIL import Image

    user = "00000000-0000-4000-8000-0000000000c7"
    one = await upload(client, "travel-dashboard", user)
    again = await upload(client, "travel-dashboard", user)
    assert again["id"] == one["id"] and again["duplicate"]
    buf = io.BytesIO()
    Image.open(SAMPLES / "travel-dashboard.png").convert("RGB").save(buf, "JPEG", quality=85)
    near = await upload(client, "travel-copy", user, data=buf.getvalue())
    assert near["nearDuplicate"]["imageId"] == one["id"]
    r = await client.post("/api/v1/images", files={"file": ("x.png", b"not an image")}, headers=as_user(user))
    assert r.status_code == 415 and r.json()["error"]["code"] == "DECODE_FAILED"


async def test_block_editing_regenerate_conflict_and_versions(client):
    user = "00000000-0000-4000-8000-0000000000c8"
    a = await analyse(client, "network-diagram", user=user)
    base = f"/api/v1/analyses/{a['id']}"
    H = as_user(user)
    r = await client.patch(f"{base}/blocks/summary", json={"content": "My summary."}, headers=H)
    assert r.json() == {"version": 2, "edited": True}
    regen = (await client.post(f"{base}/blocks/summary/regenerate", headers=H)).json()
    assert (
        regen["applied"] is False
        and regen["current"] == "My summary."
        and regen["proposal"].startswith("A hand-drawn")
    )
    view = (await client.get(base, headers=H)).json()
    assert view["version"] == 2 and view["overrides"]["summary"] == "My summary."
    r = await client.post(f"{base}/blocks/summary/accept", json={"value": regen["value"]}, headers=H)
    assert r.json()["version"] == 3
    view = (await client.get(base, headers=H)).json()
    assert "summary" not in view["overrides"] and view["edits"] == 2
    regen = (await client.post(f"{base}/blocks/payload.explanation/regenerate", headers=H)).json()
    assert regen["applied"] is True and regen["version"] == 4
    assert (await client.post(f"{base}/blocks/palette/regenerate", headers=H)).status_code == 422
    r = await client.post(f"{base}/uncertain/el_7", json={"resolution": "accepted"}, headers=H)
    view = (await client.get(base, headers=H)).json()
    el7 = next(e for e in view["elements"] if e["id"] == "el_7")
    assert el7["label"] == "Redis?" and el7["verified"] and el7["layer"] == "components"
    md = (await client.get(f"{base}/export?format=md", headers=H)).text
    assert "Redis?" in md
    r = await client.post(f"{base}/versions/1/restore", headers=H)
    view = (await client.get(base, headers=H)).json()
    assert next(e for e in view["elements"] if e["id"] == "el_7")["label"] == "Reclis?"
    assert [v["version"] for v in (await client.get(f"{base}/versions", headers=H)).json()][0] == view[
        "version"
    ]


async def test_exports(client):
    user = "00000000-0000-4000-8000-0000000000c9"
    a = await analyse(client, "travel-dashboard", user=user)
    H = as_user(user)
    base = f"/api/v1/analyses/{a['id']}/export"
    pack = await client.get(f"{base}?format=pack", headers=H)
    assert pack.headers["x-token-count"].isdigit() and "<image_context" in pack.text
    doc = (await client.get(f"{base}?format=json", headers=H)).json()
    assert doc["schema_version"] == "2.1" and doc["palette"]
    assert doc["tables"][0]["rows"][1] == ["Hotel Avenida", "3 nights · Feb 02", "$412"]
    csv = await client.get(f"{base}?format=csv", headers=H)
    assert csv.headers["content-type"].startswith("text/csv")
    assert csv.text.splitlines()[0] == "Lisbon → Porto,Train · Feb 02,$64"
    assert (await client.get(f"{base}?format=csv&table=2", headers=H)).status_code == 404
    md = (await client.get(f"{base}?format=md", headers=H)).text
    assert "## Tables" in md and "| SFO → DPS | Flight · Mar 14 | $808 |" in md
    tokens = (await client.get(f"{base}?format=tokens", headers=H)).json()
    assert tokens["components"] and tokens["color"]["palette-1"]["$value"].startswith("#")
    chart = await analyse(client, "revenue-chart", user=user)
    r = await client.get(f"/api/v1/analyses/{chart['id']}/export?format=tokens", headers=H)
    assert r.status_code == 422
    r = await client.get(f"/api/v1/analyses/{chart['id']}/export?format=csv", headers=H)
    assert r.status_code == 422 and "No tables" in r.json()["error"]["message"]


async def test_chat_cites_elements_and_is_stored(client):
    user = "00000000-0000-4000-8000-0000000000d1"
    a = await analyse(client, "login-screen", user=user)
    H = as_user(user)
    r = await client.post(
        f"/api/v1/analyses/{a['id']}/chat", json={"message": "Where is the sign in button?"}, headers=H
    )
    done = [line for line in r.text.splitlines() if line.startswith("data: ") and '"message"' in line][-1]
    msg = json.loads(done[6:])["message"]
    assert msg["role"] == "assistant" and "el_5" in msg["citedIds"]
    hist = (await client.get(f"/api/v1/analyses/{a['id']}/chat", headers=H)).json()
    assert [m["role"] for m in hist] == ["user", "assistant"]
    r = await client.post(f"/api/v1/analyses/{a['id']}/chat", json={"message": ""}, headers=H)
    assert r.status_code == 422


async def test_projects_and_project_chat(client):
    user = "00000000-0000-4000-8000-0000000000d2"
    H = as_user(user)
    p = (await client.post("/api/v1/projects", json={"name": "CN notes"}, headers=H)).json()
    img = await upload(client, "network-diagram", user)
    await client.post("/api/v1/analyses", json={"image_id": img["id"], "project_id": p["id"]}, headers=H)
    await drain()
    listed = (await client.get("/api/v1/projects", headers=H)).json()
    assert listed[0]["count"] == 1 and listed[0]["cover"]
    hits = (await client.get(f"/api/v1/search?q=postgres&project_id={p['id']}", headers=H)).json()
    assert hits and hits[0]["label"] == "PostgreSQL" and hits[0]["box"] == [398, 813, 592, 950]
    r = await client.post(
        f"/api/v1/projects/{p['id']}/chat", json={"message": "Which database is used?"}, headers=H
    )
    assert "event: sources" in r.text and "event: done" in r.text


async def test_api_tokens(client):
    user = "00000000-0000-4000-8000-0000000000d3"
    H = as_user(user)
    created = (await client.post("/api/v1/tokens", json={"label": "laptop"}, headers=H)).json()
    secret = created["secret"]
    assert secret.startswith("ick_") and created["token"]["prefix"] == secret[:10]
    bearer = {"Authorization": f"Bearer {secret}"}
    assert (await client.get("/api/v1/usage", headers=bearer)).status_code == 200
    assert (await client.post("/api/v1/tokens", json={"label": "x"}, headers=bearer)).status_code == 403
    await client.delete(f"/api/v1/tokens/{created['token']['id']}", headers=H)
    r = await client.get("/api/v1/usage", headers=bearer)
    assert r.status_code == 401 and r.json()["error"]["code"] == "UNAUTHORIZED"


async def test_delete_image_cascades_and_removes_file(client):
    from pathlib import Path

    from app.core.config import get_settings
    from app.db.session import fetch_one, tx

    user = "00000000-0000-4000-8000-0000000000d4"
    a = await analyse(client, "revenue-chart", user=user)
    files = list(Path(get_settings().local_storage_dir).glob(f"{user}/*"))
    assert len(files) == 1
    assert (await client.delete(f"/api/v1/images/{a['imageId']}", headers=as_user(user))).status_code == 204
    assert not files[0].exists()
    async with tx() as conn:
        left = await fetch_one(
            conn,
            "select (select count(*) from analyses where owner_id=:o) + (select count(*) from context_chunks where owner_id=:o) "
            "+ (select count(*) from context_versions where owner_id=:o) as n",
            o=user,
        )
    assert left["n"] == 0


async def test_signed_file_urls_expire_and_reject_tampering(client):
    a = await analyse(client, "travel-dashboard", user="00000000-0000-4000-8000-0000000000d5")
    url = a["image"]["url"].replace("http://localhost:8000", "")
    assert (await client.get(url.replace("sig=", "sig=x"))).status_code == 403
    assert (await client.get(url.replace("exp=", "exp=1"))).status_code == 403


async def test_errors_have_one_shape(client):
    r = await client.get("/api/v1/analyses/not-a-uuid", headers=A)
    assert r.status_code == 404 and set(r.json()["error"]) == {"code", "message", "retryable"}
    r = await client.post("/api/v1/analyses", json={"mode": "auto"}, headers=A)
    assert r.status_code == 422 and r.json()["error"]["code"] == "INVALID_REQUEST"
