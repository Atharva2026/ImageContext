import os
import tempfile

_tmp = tempfile.mkdtemp(prefix="ic-test-")
os.environ.update(
    {
        "ENV": "test",
        "DATABASE_URL": os.environ.get(
            "TEST_DATABASE_URL", "postgresql+asyncpg://postgres@localhost:54329/imagecontext_test"
        ),
        "VISION_PROVIDER": "fake",
        "WORKER_ENABLED": "false",
        "AUTH_MODE": "dev",
        "STORAGE_BACKEND": "local",
        "LOCAL_STORAGE_DIR": _tmp,
        "RATE_LIMIT_PER_MINUTE": "100000",
        "GEMINI_API_KEY": "",
    }
)

from pathlib import Path  # noqa: E402

import httpx  # noqa: E402
import pytest  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import create_async_engine  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "samples"
USER_A = "00000000-0000-4000-8000-00000000000a"
USER_B = "00000000-0000-4000-8000-00000000000b"


@pytest.fixture(scope="session", autouse=True)
async def database():
    url = os.environ["DATABASE_URL"]
    engine = create_async_engine(url)
    async with engine.begin() as conn:
        await conn.execute(text("drop schema public cascade"))
        await conn.execute(text("create schema public"))
    await engine.dispose()
    from alembic.config import Config

    from alembic import command

    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "alembic"))
    cfg.attributes["database_url"] = url
    import asyncio

    await asyncio.to_thread(command.upgrade, cfg, "head")
    yield
    from app.db.session import dispose_engine

    await dispose_engine()


@pytest.fixture(autouse=True)
def fresh_provider():
    from app.core.config import get_settings
    from app.providers import base
    from app.providers.fake import FakeProvider

    base._breaker = None
    provider = FakeProvider(ROOT / get_settings().fake_recordings_dir)
    base.set_provider(provider)
    yield provider
    base.set_provider(None)


@pytest.fixture
async def client():
    from app.main import app

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        yield c


def as_user(user: str) -> dict:
    return {"X-Dev-User": user}


async def upload(
    client, name: str = "travel-dashboard", user: str = USER_A, data: bytes | None = None
) -> dict:
    payload = data if data is not None else (SAMPLES / f"{name}.png").read_bytes()
    r = await client.post("/api/v1/images", files={"file": (f"{name}.png", payload)}, headers=as_user(user))
    assert r.status_code == 201, r.text
    return r.json()


async def drain() -> int:
    """Run queued jobs in-process (the worker is disabled in tests)."""
    from app.worker.queue import claim, process

    n = 0
    while (job := await claim()) is not None:
        await process(job)
        n += 1
    return n


async def analyse(client, name: str = "travel-dashboard", user: str = USER_A, mode: str = "auto") -> dict:
    img = await upload(client, name, user)
    r = await client.post(
        "/api/v1/analyses", json={"image_id": img["id"], "mode": mode}, headers=as_user(user)
    )
    assert r.status_code == 202, r.text
    await drain()
    r = await client.get(f"/api/v1/analyses/{r.json()['analysis_id']}", headers=as_user(user))
    return r.json()
