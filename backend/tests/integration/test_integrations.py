"""Obsidian zip export and the Notion push (Notion faked with an httpx.MockTransport)."""

import io
import json
import zipfile

import httpx
import pytest

from app.services import integrations
from app.services.integrations import decrypt, encrypt, markdown_blocks, parse_page_id, rich
from tests.conftest import as_user, drain, upload

USER = "00000000-0000-4000-8000-0000000000b7"
H = as_user(USER)
PAGE = "0123456789abcdef0123456789abcdef"


async def _analysis(client, name="travel-dashboard") -> str:
    img = await upload(client, name, USER)
    a = (await client.post("/api/v1/analyses", json={"image_id": img["id"]}, headers=H)).json()
    await drain()
    return a["analysis_id"]


async def test_obsidian_zip_has_note_and_image(client):
    aid = await _analysis(client)
    r = await client.get(f"/api/v1/analyses/{aid}/export?format=obsidian", headers=H)
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    assert r.headers["content-disposition"].endswith('.obsidian.zip"')
    z = zipfile.ZipFile(io.BytesIO(r.content))
    names = sorted(z.namelist())
    note_name = next(n for n in names if n.endswith(".md"))
    image_name = next(n for n in names if n.endswith(".png"))
    assert note_name.split("/")[0] == image_name.split("/")[0]
    note = z.read(note_name).decode()
    assert note.startswith("---\ntitle: ")
    front = note.split("---")[1]
    assert "tags: [imagecontext, ui" in front and f"imagecontext_id: {aid}" in front
    assert f"![[{image_name.split('/')[1]}]]" in note
    assert "Hotel Avenida" in note  # the table made it into the note
    assert z.read(image_name)[:4] == b"\x89PNG"


class FakeNotion:
    def __init__(self, *, page_status=200, upload_ok=True):
        self.requests: list[httpx.Request] = []
        self.page_status, self.upload_ok = page_status, upload_ok

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.requests.append(req)
        path, m = req.url.path.removeprefix("/v1"), req.method
        if req.headers.get("authorization") != "Bearer secret_good":
            return httpx.Response(401, json={"message": "API token is invalid."})
        if path == "/users/me":
            return httpx.Response(200, json={"bot": {"workspace_name": "Mira's notes"}})
        if m == "GET" and path.startswith("/pages/"):
            if self.page_status != 200:
                return httpx.Response(self.page_status, json={"message": "Could not find page"})
            return httpx.Response(
                200,
                json={
                    "url": "https://notion.so/Inbox-x",
                    "properties": {"title": {"type": "title", "title": [{"plain_text": "Inbox"}]}},
                },
            )
        if path == "/file_uploads":
            return httpx.Response(200 if self.upload_ok else 400, json={"id": "fu_1"})
        if path == "/file_uploads/fu_1/send":
            return httpx.Response(200, json={"id": "fu_1", "status": "uploaded"})
        if m == "POST" and path == "/pages":
            return httpx.Response(200, json={"id": "new-page", "url": "https://notion.so/new-page"})
        if m == "PATCH" and path.startswith("/blocks/"):
            return httpx.Response(200, json={})
        return httpx.Response(404, json={"message": f"unexpected {m} {path}"})


@pytest.fixture
def notion(monkeypatch):
    fake = FakeNotion()
    monkeypatch.setattr(integrations, "transport", httpx.MockTransport(fake))
    return fake


async def test_notion_connect_send_disconnect(client, notion):
    assert (await client.get("/api/v1/integrations", headers=H)).json() == {"notion": None}
    aid = await _analysis(client)
    assert (await client.post(f"/api/v1/analyses/{aid}/notion", headers=H)).status_code == 404

    bad = await client.put(
        "/api/v1/integrations/notion", json={"token": "secret_bad", "parent": PAGE}, headers=H
    )
    assert bad.status_code == 400 and bad.json()["error"]["code"] == "NOTION_UNAUTHORIZED"
    nonsense = await client.put(
        "/api/v1/integrations/notion", json={"token": "secret_good", "parent": "hello"}, headers=H
    )
    assert nonsense.status_code == 422

    r = await client.put(
        "/api/v1/integrations/notion",
        json={"token": "secret_good", "parent": f"https://www.notion.so/Inbox-{PAGE}?pvs=4"},
        headers=H,
    )
    assert r.status_code == 200, r.text
    assert r.json()["notion"]["parentTitle"] == "Inbox" and r.json()["notion"]["workspace"] == "Mira's notes"
    assert "secret_good" not in r.text

    sent = await client.post(f"/api/v1/analyses/{aid}/notion", headers=H)
    assert sent.status_code == 200, sent.text
    assert sent.json()["url"] == "https://notion.so/new-page" and sent.json()["image"] is True
    create = next(q for q in notion.requests if q.method == "POST" and q.url.path == "/v1/pages")
    body = json.loads(create.content)
    assert body["parent"] == {"page_id": parse_page_id(PAGE)}
    assert body["children"][0]["type"] == "image"
    assert any(b["type"] == "table" for b in body["children"])
    assert (await client.get("/api/v1/integrations", headers=H)).json()["notion"]["lastUsedAt"]

    other = as_user("00000000-0000-4000-8000-0000000000b8")
    assert (await client.post(f"/api/v1/analyses/{aid}/notion", headers=other)).status_code == 404
    assert (await client.delete("/api/v1/integrations/notion", headers=H)).status_code == 204
    assert (await client.get("/api/v1/integrations", headers=H)).json() == {"notion": None}


async def test_notion_page_not_shared_with_integration(client, monkeypatch):
    monkeypatch.setattr(integrations, "transport", httpx.MockTransport(FakeNotion(page_status=404)))
    r = await client.put(
        "/api/v1/integrations/notion", json={"token": "secret_good", "parent": PAGE}, headers=H
    )
    assert r.status_code == 400 and r.json()["error"]["code"] == "NOTION_NO_ACCESS"


def test_markdown_to_blocks_and_helpers():
    md = "## Text\n\n- **Bold** and `code`\n1. first\n> quote\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\nplain"
    kinds = [b["type"] for b in markdown_blocks(md)]
    assert kinds == ["heading_2", "bulleted_list_item", "numbered_list_item", "quote", "table", "paragraph"]
    table = markdown_blocks("| a | b |\n|---|---|\n| 1 |")[0]["table"]
    assert table["table_width"] == 2 and len(table["children"]) == 2
    parts = rich("x **b** `c`")
    assert parts[1]["annotations"] == {"bold": True} and parts[3]["annotations"] == {"code": True}
    assert len(rich("y" * 4000)) == 3
    assert decrypt(encrypt("secret_abc")) == "secret_abc" and encrypt("s") != "s"
    assert parse_page_id("0123456789ABCDEF0123456789ABCDEF") == "01234567-89ab-cdef-0123-456789abcdef"
