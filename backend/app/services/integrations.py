"""Per-user integrations. Notion for now: connect with an internal-integration token and a parent page,
then send an analysis there as a page (text, headings, lists, tables and the image itself).

The token is encrypted with a key derived from SIGNING_SECRET and is never returned to the client."""

from __future__ import annotations

import base64
import hashlib
import json
import re
from typing import Any

import httpx
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings
from app.core.errors import AppError, NotFound
from app.db.session import execute, fetch_one, tx
from app.pipeline.render import plain_title, render_markdown
from app.providers.base import image_mime

NOTION_API = "https://api.notion.com/v1"
NOTION_VERSION = "2022-06-28"
MAX_TEXT = 1900  # Notion caps a rich-text item at 2000 characters
BATCH = 90  # and a children append at 100 blocks

# Tests swap this for an httpx.MockTransport.
transport: httpx.AsyncBaseTransport | None = None


def _fernet() -> Fernet:
    key = hashlib.sha256(("integrations:" + get_settings().signing_secret).encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt(secret: str) -> str:
    return _fernet().encrypt(secret.encode()).decode()


def decrypt(token: str) -> str:
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        raise AppError(
            "INTEGRATION_BROKEN",
            "The saved Notion token can no longer be read (the server's secret changed). Connect Notion again.",
            409,
        ) from None


PAGE_ID = re.compile(r"([0-9a-f]{32})(?:[?#].*)?$", re.I)


def parse_page_id(value: str) -> str:
    """Accepts a page id with or without dashes, or a Notion page URL."""
    v = value.strip().replace("-", "")
    m = PAGE_ID.search(v)
    if not m:
        raise AppError("INVALID_PAGE", "Paste the Notion page's link or its 32-character id.", 422)
    h = m.group(1).lower()
    return f"{h[:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:]}"


def _client(secret: str) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url=NOTION_API,
        headers={"Authorization": f"Bearer {secret}", "Notion-Version": NOTION_VERSION},
        timeout=20,
        transport=transport,
    )


def _notion_error(r: httpx.Response) -> AppError:
    try:
        msg = r.json().get("message", "")
    except ValueError:
        msg = ""
    if r.status_code == 401:
        return AppError("NOTION_UNAUTHORIZED", "Notion rejected the token. Check it, or connect again.", 400)
    if r.status_code == 404:
        return AppError(
            "NOTION_NO_ACCESS",
            "Notion cannot see that page. Open it in Notion, choose ··· → Connections, and add your integration.",
            400,
        )
    if r.status_code == 429:
        return AppError("NOTION_BUSY", "Notion is rate-limiting us. Try again in a minute.", 503, True)
    return AppError("NOTION_ERROR", f"Notion said: {msg or r.status_code}", 502, r.status_code >= 500)


# ── Markdown → Notion blocks ──────────────────────────────────────────────────────────────────────

INLINE = re.compile(r"(\*\*[^*]+\*\*|`[^`]+`)")


def rich(text: str) -> list[dict]:
    """Rich text with **bold** and `code`, chunked under Notion's per-item limit."""
    out: list[dict] = []
    for part in INLINE.split(text):
        if not part:
            continue
        ann: dict[str, bool] = {}
        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            part, ann = part[2:-2], {"bold": True}
        elif part.startswith("`") and part.endswith("`") and len(part) > 2:
            part, ann = part[1:-1], {"code": True}
        for i in range(0, len(part), MAX_TEXT):
            item: dict[str, Any] = {"type": "text", "text": {"content": part[i : i + MAX_TEXT]}}
            if ann:
                item["annotations"] = ann
            out.append(item)
    return out


def _block(kind: str, text: str) -> dict:
    return {"object": "block", "type": kind, kind: {"rich_text": rich(text)}}


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def markdown_blocks(md: str) -> list[dict]:
    blocks: list[dict] = []
    lines = md.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        s = line.strip()
        if not s:
            i += 1
            continue
        if s.startswith("```"):
            lang, body = s[3:].strip(), []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                body.append(lines[i])
                i += 1
            i += 1
            blocks.append(
                {
                    "object": "block",
                    "type": "code",
                    "code": {
                        "rich_text": [
                            {"type": "text", "text": {"content": c}} for c in _chunks("\n".join(body))
                        ],
                        "language": lang
                        if lang in ("json", "markdown", "latex", "mermaid")
                        else "plain text",
                    },
                }
            )
            continue
        if s.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = _cells(lines[i])
                if not all(set(c) <= set("-: ") for c in cells):
                    rows.append(cells)
                i += 1
            width = max(len(r) for r in rows)
            blocks.append(
                {
                    "object": "block",
                    "type": "table",
                    "table": {
                        "table_width": width,
                        "has_column_header": True,
                        "has_row_header": False,
                        "children": [
                            {
                                "object": "block",
                                "type": "table_row",
                                "table_row": {"cells": [rich(c) for c in r + [""] * (width - len(r))]},
                            }
                            for r in rows
                        ],
                    },
                }
            )
            continue
        if m := re.match(r"^(#{1,3})\s+(.*)$", s):
            blocks.append(_block(f"heading_{len(m.group(1))}", m.group(2)))
        elif m := re.match(r"^[-*]\s+(.*)$", s):
            blocks.append(_block("bulleted_list_item", m.group(1)))
        elif m := re.match(r"^\d+[.)]\s+(.*)$", s):
            blocks.append(_block("numbered_list_item", m.group(1)))
        elif s.startswith(">"):
            blocks.append(_block("quote", s.lstrip("> ")))
        else:
            blocks.append(_block("paragraph", s))
        i += 1
    return blocks


def _chunks(text: str) -> list[str]:
    return [text[i : i + MAX_TEXT] for i in range(0, len(text), MAX_TEXT)] or [""]


# ── Service ───────────────────────────────────────────────────────────────────────────────────────


async def status(owner: str) -> dict:
    async with tx() as conn:
        r = await fetch_one(
            conn,
            "select config, created_at, last_used_at from integrations where owner_id=:o and provider='notion'",
            o=owner,
        )
    if not r:
        return {"notion": None}
    return {
        "notion": {
            "workspace": r["config"].get("workspace"),
            "parentTitle": r["config"].get("parent_title"),
            "parentUrl": r["config"].get("parent_url"),
            "connectedAt": r["created_at"].isoformat(),
            "lastUsedAt": r["last_used_at"].isoformat() if r["last_used_at"] else None,
        }
    }


async def connect_notion(owner: str, token: str, parent: str) -> dict:
    token = token.strip()
    if not token or len(token) > 300:
        raise AppError("INVALID_TOKEN", "Paste the integration's secret from notion.so/my-integrations.", 422)
    page_id = parse_page_id(parent)
    async with _client(token) as c:
        me = await c.get("/users/me")
        if me.status_code != 200:
            raise _notion_error(me)
        page = await c.get(f"/pages/{page_id}")
        if page.status_code != 200:
            raise _notion_error(page)
    p = page.json()
    title = next(
        (
            "".join(t["plain_text"] for t in v.get("title", []))
            for v in p.get("properties", {}).values()
            if v.get("type") == "title"
        ),
        "",
    )
    config = {
        "parent_id": page_id,
        "parent_title": title or "Untitled",
        "parent_url": p.get("url"),
        "workspace": (me.json().get("bot") or {}).get("workspace_name"),
    }
    async with tx() as conn:
        await execute(
            conn,
            """insert into integrations (owner_id, provider, secret_enc, config)
               values (:o, 'notion', :s, cast(:c as jsonb))
               on conflict (owner_id, provider) do update
               set secret_enc = excluded.secret_enc, config = excluded.config, created_at = now(), last_used_at = null""",
            o=owner,
            s=encrypt(token),
            c=json.dumps(config),
        )
    return await status(owner)


async def disconnect_notion(owner: str) -> None:
    async with tx() as conn:
        await execute(conn, "delete from integrations where owner_id=:o and provider='notion'", o=owner)


async def _upload_image(c: httpx.AsyncClient, data: bytes, filename: str) -> str | None:
    """Notion's direct upload. If the workspace or API version refuses it, the page goes without the image."""
    mime = image_mime(data)
    r = await c.post("/file_uploads", json={"filename": filename, "content_type": mime})
    if r.status_code != 200:
        return None
    fid = r.json()["id"]
    sent = await c.post(f"/file_uploads/{fid}/send", files={"file": (filename, data, mime)})
    return fid if sent.status_code == 200 else None


async def send_to_notion(owner: str, analysis_id: str) -> dict:
    from app.services.analyses import _load_current
    from app.storage import get_storage

    async with tx() as conn:
        row = await fetch_one(
            conn,
            "select secret_enc, config from integrations where owner_id=:o and provider='notion'",
            o=owner,
        )
    if not row:
        raise NotFound("Notion connection")
    secret, config = decrypt(row["secret_enc"]), row["config"]
    a, doc, overrides = await _load_current(owner, analysis_id)
    md = render_markdown(doc, overrides, model=a["model"] or "", created_at=a["created_at"])
    title = plain_title(doc.title)
    body = markdown_blocks(md.partition("\n")[2])  # the page title replaces the Markdown H1

    async with _client(secret) as c:
        image = await get_storage().get(a["storage_path"])
        fid = await _upload_image(c, image, a["original_filename"] or "image.png")
        head: list[dict] = []
        if fid:
            head.append(
                {
                    "object": "block",
                    "type": "image",
                    "image": {"type": "file_upload", "file_upload": {"id": fid}},
                }
            )
        else:
            head.append(
                _block("callout", "The image could not be uploaded to Notion; it is still in ImageContext.")
            )
        blocks = head + body
        r = await c.post(
            "/pages",
            json={
                "parent": {"page_id": config["parent_id"]},
                "icon": {"type": "emoji", "emoji": "🖼️"},
                "properties": {"title": {"title": [{"type": "text", "text": {"content": title[:MAX_TEXT]}}]}},
                "children": blocks[:BATCH],
            },
        )
        if r.status_code != 200:
            raise _notion_error(r)
        page = r.json()
        for i in range(BATCH, len(blocks), BATCH):
            more = await c.patch(f"/blocks/{page['id']}/children", json={"children": blocks[i : i + BATCH]})
            if more.status_code != 200:
                raise _notion_error(more)

    async with tx() as conn:
        await execute(
            conn,
            "update integrations set last_used_at=now() where owner_id=:o and provider='notion'",
            o=owner,
        )
    return {"url": page.get("url"), "pageId": page["id"], "blocks": len(blocks), "image": bool(fid)}
