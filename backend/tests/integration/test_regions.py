"""Ask about a region: crop, answer, optionally keep it as a verified element."""

from app.db.session import tx
from tests.conftest import analyse, as_user

USER = "00000000-0000-4000-8000-0000000000e1"
H = as_user(USER)


async def test_ask_region_answers_from_the_crop_and_counts(client):
    a = await analyse(client, "login-screen", USER)
    r = await client.post(
        f"/api/v1/analyses/{a['id']}/regions/ask",
        json={"box_2d": [645, 595, 720, 880], "question": "what does this do?"},
        headers=H,
    )
    assert r.status_code == 200, r.text
    ans = r.json()
    assert ans["label"] == "Sign in" and ans["kind"] == "button" and ans["text"] == "Sign in"
    assert "el_5" in ans["answer"] and 0 < ans["confidence"] <= 1
    # Asking is free of side effects on the analysis itself.
    after = (await client.get(f"/api/v1/analyses/{a['id']}", headers=H)).json()
    assert after["version"] == 1

    empty = await client.post(
        f"/api/v1/analyses/{a['id']}/regions/ask", json={"box_2d": [900, 10, 990, 60]}, headers=H
    )
    assert empty.json()["label"] == "Unidentified region" and empty.json()["confidence"] == 0


async def test_bad_boxes_and_limit(client):
    a = await analyse(client, "login-screen", "00000000-0000-4000-8000-0000000000e2")
    h = as_user("00000000-0000-4000-8000-0000000000e2")
    for box in ([0, 0, 2, 2], [10, 10, 5, 50], [0, 0, 1200, 50], [1, 2, 3]):
        r = await client.post(f"/api/v1/analyses/{a['id']}/regions/ask", json={"box_2d": box}, headers=h)
        assert r.status_code == 422, box
    async with tx() as conn:
        await conn.exec_driver_sql(f"update analyses set region_count = 100 where id = '{a['id']}'")
    r = await client.post(
        f"/api/v1/analyses/{a['id']}/regions/ask", json={"box_2d": [0, 0, 500, 500]}, headers=h
    )
    assert r.status_code == 429 and r.json()["error"]["code"] == "REGION_LIMIT"
    other = await client.post(
        f"/api/v1/analyses/{a['id']}/regions/ask", json={"box_2d": [0, 0, 500, 500]}, headers=H
    )
    assert other.status_code == 404


async def test_add_region_as_element_makes_a_new_searchable_version(client):
    a = await analyse(client, "login-screen", "00000000-0000-4000-8000-0000000000e3")
    h = as_user("00000000-0000-4000-8000-0000000000e3")
    n_before = len(a["elements"])
    r = await client.post(
        f"/api/v1/analyses/{a['id']}/elements",
        json={
            "box_2d": [780, 640, 820, 840],
            "label": "Create account link",
            "kind": "button",
            "confidence": 0.8,
        },
        headers=h,
    )
    assert r.status_code == 201, r.text
    assert r.json() == {"version": 2, "id": "el_13"}
    after = (await client.get(f"/api/v1/analyses/{a['id']}", headers=h)).json()
    assert after["version"] == 2 and len(after["elements"]) == n_before + 1
    el = next(e for e in after["elements"] if e["id"] == "el_13")
    assert el["label"] == "Create account link" and el["verified"] and el["layer"] == "components"

    txt = await client.post(
        f"/api/v1/analyses/{a['id']}/elements",
        json={"box_2d": [900, 100, 950, 400], "label": "Footer", "kind": "text", "text": "© Wayfare 2026"},
        headers=h,
    )
    assert txt.json()["id"] == "el_14"
    hits = (await client.get("/api/v1/search", params={"q": "Wayfare 2026"}, headers=h)).json()
    assert hits and hits[0]["analysisId"] == a["id"], hits[:1]
