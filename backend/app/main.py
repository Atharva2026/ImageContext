"""FastAPI app: API routes + the in-process worker started in the lifespan hook (blueprint §4)."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1 import analyses, auth, misc
from app.core.config import get_settings
from app.core.errors import error_body, install_error_handlers
from app.core.logging import log, setup_logging
from app.core.security import limiter
from app.db.session import dispose_engine
from app.providers.base import breaker, get_provider
from app.worker.queue import Worker


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    setup_logging(s.log_level)
    worker = Worker()
    if s.worker_enabled:
        worker.start()
    log.info(
        "started", extra={"model": s.vision_model if get_provider().name == "gemini" else "fake-recorded"}
    )
    yield
    await worker.shutdown()
    await dispose_engine()


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(
        title="ImageContext AI",
        version="2.0",
        description="Grounded visual-context engine: images → verified, structured, searchable context.",
        lifespan=lifespan,
    )
    install_error_handlers(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=s.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Token-Count", "Content-Disposition"],
    )

    @app.middleware("http")
    async def rate_limit(request: Request, call_next):
        if request.url.path.startswith("/api/") and not request.url.path.startswith("/api/v1/files/"):
            ip = request.client.host if request.client else "unknown"
            if not limiter.check(ip, s.rate_limit_per_minute):
                return JSONResponse(
                    error_body("RATE_LIMITED", "Too many requests. Slow down a little.", True), 429
                )
        return await call_next(request)

    app.include_router(analyses.router, prefix="/api/v1")
    app.include_router(misc.router, prefix="/api/v1")
    app.include_router(auth.router, prefix="/api/v1")

    @app.get("/health", tags=["meta"])
    async def health():
        p = get_provider()
        return {
            "ok": True,
            "provider": p.name,
            "model": s.vision_model if p.name == "gemini" else "fake-recorded",
            "breakerOpen": breaker().is_open,
            "promptVersion": s.prompt_version,
        }

    return app


app = create_app()
