"""Provider layer (blueprint §7). The pipeline only sees this interface."""

from __future__ import annotations

import asyncio
import random
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any, Protocol

from pydantic import BaseModel

from app.core.config import get_settings
from app.core.logging import log


class ProviderResult(BaseModel):
    raw_text: str
    parsed: dict | None
    model: str
    input_tokens: int
    output_tokens: int
    latency_ms: int


class ProviderError(Exception):
    """retryable=True only for 429 / 5xx / timeouts (blueprint §7)."""

    def __init__(
        self,
        message: str,
        *,
        status: int | None = None,
        retryable: bool = False,
        code: str | None = None,
        user_message: str | None = None,
    ):
        super().__init__(message)
        self.status, self.retryable = status, retryable
        self.code, self.user_message = code, user_message  # set when the user should see something specific


class VisionProvider(Protocol):
    name: str

    async def classify(
        self, image: bytes, labels: list[str], *, system: str, schema: dict
    ) -> ProviderResult: ...

    async def extract(
        self, image: bytes, system: str, schema: dict, known_facts: dict, *, model: str | None = None
    ) -> ProviderResult: ...

    async def read_region(
        self, crop: bytes, *, system: str, context: dict | None = None
    ) -> ProviderResult: ...

    async def ask_region(
        self, crop: bytes, *, system: str, question: str, context: dict
    ) -> ProviderResult: ...

    def chat(
        self, image: bytes | None, context: dict, messages: list[dict], *, system: str
    ) -> AsyncIterator[str]: ...

    async def complete_text(self, system: str, prompt: str) -> ProviderResult: ...

    async def complete_json(
        self, system: str, prompt: str, schema: dict, *, task: str, material: dict | None = None
    ) -> ProviderResult:
        """Text in, schema-shaped JSON out. `task` and `material` let the offline provider answer without a model."""
        ...

    async def embed(self, texts: list[str], *, query: bool = False) -> list[list[float]]: ...


# ── Retry with backoff + jitter, and a circuit breaker ───────────────────────────────────────────


class CircuitBreaker:
    """Opens after N consecutive retryable failures; the worker stops claiming jobs while open."""

    def __init__(self, threshold: int, cooldown_s: float):
        self.threshold, self.cooldown_s = threshold, cooldown_s
        self.failures = 0
        self.opened_at: float | None = None

    @property
    def is_open(self) -> bool:
        if self.opened_at is None:
            return False
        if time.monotonic() - self.opened_at >= self.cooldown_s:
            return False  # half-open: let one attempt through
        return True

    def success(self) -> None:
        self.failures, self.opened_at = 0, None

    def failure(self) -> None:
        self.failures += 1
        if self.failures >= self.threshold:
            if self.opened_at is None:
                log.warning("provider circuit opened", extra={"code": "BREAKER_OPEN"})
            self.opened_at = time.monotonic()


_breaker: CircuitBreaker | None = None


def breaker() -> CircuitBreaker:
    global _breaker
    if _breaker is None:
        s = get_settings()
        _breaker = CircuitBreaker(s.breaker_threshold, s.breaker_cooldown_s)
    return _breaker


async def with_retries[T](
    call: Callable[[], Awaitable[T]], *, attempts: int | None = None, base_s: float = 0.6
) -> T:
    attempts = attempts or get_settings().provider_max_retries
    for i in range(attempts):
        try:
            result = await call()
            breaker().success()
            return result
        except ProviderError as exc:
            if not exc.retryable:
                raise
            breaker().failure()
            if i == attempts - 1 or breaker().is_open:
                raise
            delay = base_s * (2**i) * (0.5 + random.random())  # exponential backoff with full-ish jitter
            log.info("provider retry", extra={"attempt": i + 1, "code": exc.status})
            await asyncio.sleep(delay)
    raise AssertionError("unreachable")


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def cost_usd(input_tokens: int, output_tokens: int) -> float:
    s = get_settings()
    return round(input_tokens / 1e6 * s.input_usd_per_mtok + output_tokens / 1e6 * s.output_usd_per_mtok, 6)


def image_mime(data: bytes) -> str:
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return "image/png"


_provider: VisionProvider | None = None


def get_provider() -> VisionProvider:
    global _provider
    if _provider is None:
        s = get_settings()
        if s.effective_provider == "gemini":
            from app.providers.gemini import GeminiProvider

            _provider = GeminiProvider(s)
        else:
            from app.providers.fake import FakeProvider

            _provider = FakeProvider(s.fake_recordings_dir)
    return _provider


def set_provider(provider: VisionProvider | None) -> None:
    """Tests swap providers here."""
    global _provider
    _provider = provider


def as_json(value: Any) -> str:
    import json

    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
