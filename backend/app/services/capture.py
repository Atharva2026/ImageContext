"""Analyse a web page from its URL: take a screenshot in a headless browser, then treat it like an upload.

Off unless URL_CAPTURE_ENABLED=true and Playwright is installed (`uv sync --extra web` then
`playwright install chromium`). The server fetches URLs a user typed, so it guards against SSRF: only
http(s) on ports 80/443, no credentials in the URL, and every request the page makes (redirects,
scripts, images, frames) is checked again and blocked if its host resolves to a private, loopback,
link-local or otherwise non-public address."""

from __future__ import annotations

import asyncio
import ipaddress
import socket
from collections.abc import Awaitable, Callable
from urllib.parse import urlsplit

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.logging import log

VIEWPORT = {"width": 1280, "height": 800}
MAX_HEIGHT = 4000  # long pages are cut here; the analysis is about what a person sees first


class Blocked(AppError):
    def __init__(self, message: str):
        super().__init__("URL_NOT_ALLOWED", message, 422)


def _public(ip: str) -> bool:
    addr = ipaddress.ip_address(ip)
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped:
        addr = addr.ipv4_mapped
    return addr.is_global and not addr.is_multicast


async def resolve_public(host: str) -> None:
    """Raises Blocked unless every address the host resolves to is public."""
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except socket.gaierror:
        raise AppError("URL_UNREACHABLE", f"Could not find {host}. Check the address.", 422) from None
    ips = {i[4][0] for i in infos}
    if not ips or not all(_public(ip) for ip in ips):
        raise Blocked("That address points inside a private network, so it cannot be captured.")


def check_url(url: str) -> str:
    """Static checks; the DNS check happens in resolve_public."""
    url = url.strip()
    if len(url) > 2000:
        raise Blocked("That link is too long.")
    if "://" not in url:
        url = "https://" + url
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        raise Blocked("Only http and https links can be captured.")
    if parts.username or parts.password:
        raise Blocked("Links with a username or password in them cannot be captured.")
    if not parts.hostname:
        raise Blocked("That does not look like a web address.")
    if parts.port not in (None, 80, 443):
        raise Blocked("Only the standard web ports (80 and 443) can be captured.")
    host = parts.hostname
    try:
        if not _public(host):
            raise Blocked("That address points inside a private network, so it cannot be captured.")
    except ValueError:
        if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
            raise Blocked("That address points inside a private network, so it cannot be captured.") from None
    return url


async def _playwright_capture(url: str) -> tuple[bytes, str]:
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        raise AppError(
            "URL_CAPTURE_UNAVAILABLE",
            "Web page capture is not installed on this server (uv sync --extra web; playwright install chromium).",
            501,
        ) from None

    s = get_settings()
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            channel=s.url_capture_browser or None, args=["--disable-dev-shm-usage"]
        )
        try:
            ctx = await browser.new_context(
                viewport=VIEWPORT,
                device_scale_factor=1,
                java_script_enabled=True,
                accept_downloads=False,
                service_workers="block",
                user_agent="Mozilla/5.0 ImageContext-capture",
            )
            checked: dict[str, bool] = {}

            async def guard(route):
                host = urlsplit(route.request.url).hostname or ""
                scheme = urlsplit(route.request.url).scheme
                if scheme in ("data", "blob"):
                    return await route.continue_()
                if scheme not in ("http", "https"):
                    return await route.abort()
                if host not in checked:
                    try:
                        check_url(route.request.url)
                        await resolve_public(host)
                        checked[host] = True
                    except AppError:
                        checked[host] = False
                if checked[host]:
                    return await route.continue_()
                log.warning("capture.blocked", host=host)
                return await route.abort("blockedbyclient")

            await ctx.route("**/*", guard)
            page = await ctx.new_page()
            try:
                resp = await page.goto(url, wait_until="load", timeout=s.url_capture_timeout_s * 1000)
            except Exception as exc:  # noqa: BLE001 - playwright raises its own error types
                if not checked.get(urlsplit(url).hostname or "", True):
                    raise Blocked(
                        "That page redirected into a private network, so it cannot be captured."
                    ) from None
                raise AppError("URL_UNREACHABLE", "The page did not load in time.", 422, True) from exc
            if resp is not None and resp.status >= 400:
                raise AppError("URL_UNREACHABLE", f"The page answered with HTTP {resp.status}.", 422)
            await page.wait_for_timeout(600)  # late layout and web fonts
            title = (await page.title()).strip()
            height = min(await page.evaluate("document.documentElement.scrollHeight"), MAX_HEIGHT)
            png = await page.screenshot(
                type="png",
                clip={"x": 0, "y": 0, "width": VIEWPORT["width"], "height": max(height, VIEWPORT["height"])},
            )
            return png, title
        finally:
            await browser.close()


# Tests replace this with a function that returns a fixed PNG.
capturer: Callable[[str], Awaitable[tuple[bytes, str]]] = _playwright_capture


def _filename(url: str, title: str) -> str:
    base = title or urlsplit(url).hostname or "page"
    slug = "".join(c if c.isalnum() else "-" for c in base.lower()).strip("-")[:60] or "page"
    return f"{slug}.png"


async def capture(owner: str, url: str, project_id: str | None) -> dict:
    from app.services import images

    if not get_settings().url_capture_enabled:
        raise AppError(
            "URL_CAPTURE_DISABLED",
            "Analysing web pages is turned off on this server. Set URL_CAPTURE_ENABLED=true to allow it.",
            403,
        )
    url = check_url(url)
    await resolve_public(urlsplit(url).hostname or "")
    png, title = await capturer(url)
    out = await images.upload(owner, png, _filename(url, title), project_id)
    return {**out, "sourceUrl": url, "pageTitle": title}
