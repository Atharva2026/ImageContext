"""Image storage. Local files for development; a private Supabase bucket with short-lived signed URLs in
production (blueprint §14, §19: Render's disk is ephemeral, so uploads must never rely on it)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import time
from pathlib import Path
from typing import Protocol
from urllib.parse import quote

import httpx

from app.core.config import Settings, get_settings
from app.core.errors import AppError


class Storage(Protocol):
    async def put(self, path: str, data: bytes, content_type: str) -> None: ...
    async def get(self, path: str) -> bytes: ...
    async def delete(self, path: str) -> None: ...
    async def signed_url(self, path: str) -> str: ...


def _sign(secret: str, path: str, exp: int) -> str:
    mac = hmac.new(secret.encode(), f"{path}:{exp}".encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(mac).decode().rstrip("=")


class LocalStorage:
    def __init__(self, s: Settings):
        self.s = s
        self.root = Path(s.local_storage_dir).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _file(self, path: str) -> Path:
        f = (self.root / path).resolve()
        if self.root not in f.parents:
            raise AppError("INVALID_PATH", "Invalid storage path.", 400)
        return f

    async def put(self, path: str, data: bytes, content_type: str) -> None:
        f = self._file(path)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(data)

    async def get(self, path: str) -> bytes:
        f = self._file(path)
        if not f.is_file():
            raise AppError("NOT_FOUND", "Image file not found.", 404)
        return f.read_bytes()

    async def delete(self, path: str) -> None:
        self._file(path).unlink(missing_ok=True)

    async def signed_url(self, path: str) -> str:
        exp = int(time.time()) + self.s.signed_url_ttl_s
        return f"{self.s.public_base_url}/api/v1/files/{quote(path)}?exp={exp}&sig={_sign(self.s.signing_secret, path, exp)}"

    def check_signature(self, path: str, exp: int, sig: str) -> bool:
        return exp >= time.time() and hmac.compare_digest(sig, _sign(self.s.signing_secret, path, exp))


class SupabaseStorage:
    def __init__(self, s: Settings):
        if not (s.supabase_url and s.supabase_service_key):
            raise RuntimeError("SUPABASE_URL and SUPABASE_SERVICE_KEY are required for supabase storage")
        self.s = s
        self.base = f"{s.supabase_url.rstrip('/')}/storage/v1"
        self.headers = {"Authorization": f"Bearer {s.supabase_service_key}", "apikey": s.supabase_service_key}

    async def _request(self, method: str, url: str, **kw) -> httpx.Response:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.request(method, url, headers={**self.headers, **kw.pop("headers", {})}, **kw)
        if resp.status_code >= 400:
            raise AppError("STORAGE_ERROR", "Image storage is unavailable.", 502, retryable=True)
        return resp

    async def put(self, path: str, data: bytes, content_type: str) -> None:
        await self._request(
            "POST",
            f"{self.base}/object/{self.s.storage_bucket}/{quote(path)}",
            content=data,
            headers={"Content-Type": content_type, "x-upsert": "true"},
        )

    async def get(self, path: str) -> bytes:
        return (
            await self._request("GET", f"{self.base}/object/{self.s.storage_bucket}/{quote(path)}")
        ).content

    async def delete(self, path: str) -> None:
        await self._request(
            "DELETE", f"{self.base}/object/{self.s.storage_bucket}", json={"prefixes": [path]}
        )

    async def signed_url(self, path: str) -> str:
        resp = await self._request(
            "POST",
            f"{self.base}/object/sign/{self.s.storage_bucket}/{quote(path)}",
            json={"expiresIn": self.s.signed_url_ttl_s},
        )
        return f"{self.s.supabase_url.rstrip('/')}/storage/v1{resp.json()['signedURL']}"


_storage: Storage | None = None


def get_storage() -> Storage:
    global _storage
    if _storage is None:
        s = get_settings()
        _storage = SupabaseStorage(s) if s.storage_backend == "supabase" else LocalStorage(s)
    return _storage
