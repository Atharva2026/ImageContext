"""Batches: PDF pages and multi-file uploads, checked as a whole before anything is stored."""

import io

from PIL import Image

from app.db.session import fetch_one, tx
from tests.conftest import SAMPLES, as_user, drain

BOX_TITLE = [50, 45, 110, 305]


def pdf_of(*names: str) -> bytes:
    pages = [Image.open(SAMPLES / f"{n}.png").convert("RGB") for n in names]
    buf = io.BytesIO()
    pages[0].save(buf, "PDF", save_all=True, append_images=pages[1:], resolution=150)
    return buf.getvalue()


async def test_pdf_and_image_batch_becomes_one_analysis_per_page(client):
    user = "00000000-0000-4000-8000-0000000000f1"
    H = as_user(user)
    files = [
        ("files", ("lecture.pdf", pdf_of("handwritten-notes", "network-diagram"), "application/pdf")),
        ("files", ("chart.png", (SAMPLES / "revenue-chart.png").read_bytes(), "image/png")),
    ]
    r = await client.post("/api/v1/batches", files=files, data={"mode": "auto"}, headers=H)
    assert r.status_code == 202, r.text
    body = r.json()
    assert body["items"] == 3
    b = (await client.get(f"/api/v1/batches/{body['batch_id']}", headers=H)).json()
    assert b["label"] == "2 files" and b["total"] == 3 and b["done"] == 0
    assert [i["image"]["filename"] for i in b["items"]] == [
        "lecture.pdf · p1",
        "lecture.pdf · p2",
        "chart.png",
    ]

    assert await drain() == 3
    b = (await client.get(f"/api/v1/batches/{body['batch_id']}", headers=H)).json()
    assert b["done"] == 3 and b["counts"] == {"succeeded": 3}
    # Rendered pages still match the recordings (perceptual hash), so the fake provider reads them.
    assert [i["mode"] for i in b["items"]] == ["document", "diagram", "chart"]

    middle = (await client.get(f"/api/v1/analyses/{b['items'][1]['id']}", headers=H)).json()
    assert middle["batch"] == {
        "id": body["batch_id"],
        "label": "2 files",
        "index": 1,
        "total": 3,
        "prevId": b["items"][0]["id"],
        "nextId": b["items"][2]["id"],
    }
    other = await client.get(
        f"/api/v1/batches/{body['batch_id']}", headers=as_user("00000000-0000-4000-8000-0000000000f9")
    )
    assert other.status_code == 404


async def test_batch_over_quota_creates_nothing(client):
    user = "00000000-0000-4000-8000-0000000000f2"
    H = as_user(user)
    await client.get("/api/v1/usage", headers=H)  # creates the profile
    async with tx() as conn:
        await conn.exec_driver_sql(f"update profiles set daily_quota = 2 where id = '{user}'")
    files = [
        (
            "files",
            ("three.pdf", pdf_of("login-screen", "revenue-chart", "travel-dashboard"), "application/pdf"),
        )
    ]
    r = await client.post("/api/v1/batches", files=files, headers=H)
    assert r.status_code == 429
    assert r.json()["error"]["message"] == "This batch has 3 pages, but you have 2 of 2 analyses left today."
    async with tx() as conn:
        n = await fetch_one(
            conn,
            "select (select count(*) from images where owner_id=:o) + (select count(*) from batches where owner_id=:o) as n",
            o=user,
        )
    assert n["n"] == 0


async def test_unreadable_pdf_and_bad_page_fail_the_whole_batch(client):
    H = as_user("00000000-0000-4000-8000-0000000000f3")
    r = await client.post(
        "/api/v1/batches", files=[("files", ("x.pdf", b"%PDF-1.7 broken", "application/pdf"))], headers=H
    )
    assert r.status_code == 415 and r.json()["error"]["code"] == "DECODE_FAILED"
    files = [
        ("files", ("ok.png", (SAMPLES / "login-screen.png").read_bytes(), "image/png")),
        ("files", ("bad.png", b"not an image", "image/png")),
    ]
    r = await client.post("/api/v1/batches", files=files, headers=H)
    assert r.status_code == 415 and r.json()["error"]["message"].startswith("bad.png: ")
    assert (await client.get("/api/v1/analyses", headers=H)).json()["items"] == []
