"""Settings from the environment. Model ids are never hard-coded elsewhere (blueprint §7)."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

MODES = ("ui", "diagram", "document", "chart", "general")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    env: Literal["dev", "test", "prod"] = "dev"
    database_url: str = "postgresql+asyncpg://postgres@localhost:54329/imagecontext"
    public_base_url: str = "http://localhost:8000"
    public_app_url: str = "http://localhost:5173"  # the frontend, for share links
    # Analyse a web page from its URL (needs the `web` extra and a Chromium from `playwright install`).
    url_capture_enabled: bool = False
    # Comma-separated user ids who can open /admin. Empty = nobody.
    admin_user_ids: str = ""
    evals_reports_dir: str = "../evals/reports"  # relative to backend/
    url_capture_timeout_s: int = 20
    url_capture_browser: str | None = (
        None  # None = Playwright's Chromium; "chrome" = the installed Google Chrome
    )
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:5174",
    ]

    # Vision provider. "auto" = Gemini when a key is set, otherwise the fake provider.
    vision_provider: Literal["auto", "gemini", "fake"] = "auto"
    gemini_api_key: str | None = None
    vision_model: str = "gemini-3.8-flash"
    router_model: str | None = None  # defaults to vision_model, called on a reduced image
    escalation_model: str | None = None  # stronger model tried once after a failed retry
    embedding_model: str = "gemini-embedding-001"
    embedding_dim: int = 768
    provider_timeout_s: float = 60.0
    provider_max_retries: int = 3
    # USD per million tokens. Set these from the provider's current price list.
    input_usd_per_mtok: float = 0.30
    output_usd_per_mtok: float = 2.50
    fake_recordings_dir: str = "tests/fixtures/recorded"

    # Prompts are versioned files under app/prompts/<mode>/<version>.md
    prompt_version: str = "v4"
    router_prompt_version: str = "v2"

    # Pipeline limits (blueprint §5)
    max_upload_mb: int = 10
    max_pdf_mb: int = 40
    max_pdf_pages: int = 30
    max_batch_items: int = 50
    max_pixels: int = 40_000_000
    model_long_edge: int = 2048
    router_long_edge: int = 512
    route_threshold: float = 0.6
    verify_threshold: float = 0.6
    verify_cap: int = 5
    near_duplicate_distance: int = 6

    # Auth: "local" = built-in email/password accounts (the default); "supabase" verifies Supabase JWTs;
    # "dev" skips sign-in and trusts a fixed local user (or X-Dev-User). Never use "dev" on a shared server.
    auth_mode: Literal["local", "supabase", "dev"] = "local"
    local_signup: bool = True  # false = only existing accounts can sign in
    dev_user_id: str = "00000000-0000-4000-8000-000000000001"
    supabase_url: str | None = None
    supabase_jwt_secret: str | None = None  # legacy HS256 secret; otherwise JWKS is used
    supabase_service_key: str | None = None
    jwt_audience: str = "authenticated"

    # Storage: "local" for development, "supabase" (private bucket + signed URLs) in production.
    storage_backend: Literal["local", "supabase"] = "local"
    storage_bucket: str = "images"
    local_storage_dir: str = ".storage"
    signing_secret: str = "dev-only-signing-secret-change-me"
    signed_url_ttl_s: int = 3600

    # Abuse and cost controls
    default_daily_quota: int = 50
    rate_limit_per_minute: int = 240
    max_chat_per_analysis: int = 100
    max_regenerate_per_analysis: int = 50
    max_region_questions_per_analysis: int = 100

    # Worker (runs inside the API process; only talks to the jobs table)
    worker_enabled: bool = True
    worker_concurrency: int = 2
    worker_poll_s: float = 0.5
    job_heartbeat_s: float = 5.0
    job_stale_s: float = 45.0
    job_max_attempts: int = 3
    breaker_threshold: int = 5
    breaker_cooldown_s: float = 30.0

    # Hybrid search: vector hits below this cosine similarity are ignored (provider-specific default)
    vector_min_similarity: float | None = None
    rrf_k: int = 60

    log_level: str = Field(default="INFO")

    @model_validator(mode="after")
    def _safe_for_prod(self) -> "Settings":
        if self.env == "prod":
            if self.signing_secret.startswith("dev-only"):
                raise ValueError("SIGNING_SECRET must be set in production.")
            if self.auth_mode == "dev":
                raise ValueError("AUTH_MODE=dev is not allowed in production.")
        return self

    @property
    def effective_provider(self) -> Literal["gemini", "fake"]:
        if self.vision_provider == "auto":
            return "gemini" if self.gemini_api_key else "fake"
        return self.vision_provider

    @property
    def min_similarity(self) -> float:
        if self.vector_min_similarity is not None:
            return self.vector_min_similarity
        return 0.62 if self.effective_provider == "gemini" else 0.3


@lru_cache
def get_settings() -> Settings:
    return Settings()
