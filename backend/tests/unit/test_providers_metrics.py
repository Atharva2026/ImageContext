import io
import sys
from pathlib import Path

import pytest
from PIL import Image

from app.providers.base import CircuitBreaker, ProviderError, with_retries
from app.providers.fake import FakeProvider
from tests.conftest import ROOT, SAMPLES

sys.path.insert(0, str(ROOT.parent))
from evals import metrics  # noqa: E402


async def test_fake_finds_fixture_by_perceptual_hash_after_reencode():
    p = FakeProvider(ROOT / "tests/fixtures/recorded")
    buf = io.BytesIO()
    Image.open(SAMPLES / "login-screen.png").convert("RGB").save(buf, "JPEG", quality=80)
    res = await p.classify(buf.getvalue(), [], system="", schema={})
    assert res.parsed["type"] == "ui"


async def test_fake_offline_fallback_is_honest():
    buf = io.BytesIO()
    img = Image.new("RGB", (600, 400), "white")
    img.paste(Image.new("RGB", (200, 100), "black"), (50, 50))
    img.save(buf, "PNG")
    res = await FakeProvider(None).extract(buf.getvalue(), "", {}, {"mode": "general"})
    assert "Offline demo provider" in res.parsed["summary"]
    box = res.parsed["payload"]["objects"][0]["box_2d"]
    assert box[0] < 150 and box[1] < 100  # the black block, top-left


async def test_retries_only_retryable_errors(monkeypatch):
    async def no_sleep(*_):
        return None

    monkeypatch.setattr("app.providers.base.asyncio.sleep", no_sleep)
    calls = {"n": 0}

    async def flaky():
        calls["n"] += 1
        if calls["n"] < 3:
            raise ProviderError("busy", status=429, retryable=True)
        return "ok"

    assert await with_retries(flaky, attempts=3) == "ok"

    async def bad():
        raise ProviderError("bad request", status=400, retryable=False)

    with pytest.raises(ProviderError):
        await with_retries(bad, attempts=3)


def test_circuit_breaker_opens_and_half_opens(monkeypatch):
    import time

    b = CircuitBreaker(threshold=2, cooldown_s=10)
    b.failure()
    assert not b.is_open
    b.failure()
    assert b.is_open
    monkeypatch.setattr(time, "monotonic", lambda: b.opened_at + 11)
    assert not b.is_open
    b.success()
    assert b.failures == 0


def test_metrics():
    assert metrics.cer("hello", "hello") == 0
    assert metrics.cer("helo", "hello") == pytest.approx(0.2)
    assert metrics.chart_error({"Q1": 4.0, "q2": 6.6}, {"Q1": 4.4, "Q2": 6.6}) == pytest.approx(
        0.0454, abs=1e-3
    )
    assert metrics.chart_error({}, {"Q1": 1.0}) == 1.0
    assert metrics.recall(["Sign in", "Email"], ["Sign in button", "email"]) == 1.0
    assert metrics.percentile([1, 2, 3, 4], 0.5) == 2.5


def test_path_exists():
    assert Path(SAMPLES).is_dir()


def test_daily_quota_is_not_retried_but_rate_limit_is():
    from google.genai import errors

    from app.providers.gemini import _wrap

    daily = errors.ClientError(
        429,
        {
            "error": {
                "code": 429,
                "message": "Quota exceeded: GenerateRequestsPerDayPerProjectPerModel-FreeTier",
            }
        },
    )
    burst = errors.ClientError(429, {"error": {"code": 429, "message": "Resource exhausted, try again"}})
    assert (_wrap(daily).retryable, _wrap(daily).code) == (False, "PROVIDER_QUOTA")
    assert _wrap(burst).retryable and _wrap(burst).code is None
