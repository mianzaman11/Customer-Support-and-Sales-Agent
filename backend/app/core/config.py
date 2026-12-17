"""Application settings loaded from environment variables."""

import json
from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

DEFAULT_JWT_SECRET = "change-me-in-production-at-least-32-characters"
DEFAULT_TEST_WEBHOOK_SECRET = "test-webhook-secret"


class Settings(BaseSettings):
    # env_ignore_empty: "KEY=" in .env means "not set", so the default applies instead of failing to parse "".
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore",
                                      env_ignore_empty=True)

    # General
    app_name: str = "AI Support & Sales Agent"
    environment: Literal["development", "test", "production"] = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"
    log_level: str = "INFO"
    frontend_url: str = "http://localhost:5173"
    public_api_url: str = "http://localhost:8000"
    # NoDecode: accept "https://a.com,https://b.com" from the environment instead of requiring JSON.
    cors_origins: Annotated[list[str], NoDecode] = Field(default_factory=lambda: ["http://localhost:5173"])

    # Database / Redis
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/saas"
    # Migrations run as the schema owner; the app should connect as a non-superuser role so that
    # Row-Level Security applies to it. Falls back to DATABASE_URL.
    migration_database_url: str | None = None
    db_pool_size: int = 10
    db_max_overflow: int = 20
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str | None = None
    celery_result_backend: str | None = None
    celery_task_always_eager: bool = False

    # Security
    jwt_secret_key: str = DEFAULT_JWT_SECRET
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 14
    email_token_expire_hours: int = 24
    password_reset_expire_minutes: int = 30
    cookie_secure: bool = False
    cookie_domain: str | None = None
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    login_rate_limit_per_minute: int = 10
    login_max_failed_attempts: int = 5
    login_lockout_minutes: int = 15
    public_chat_rate_limit_per_minute: int = 30

    # Email
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_use_tls: bool = False
    email_from: str = "no-reply@example.com"
    email_enabled: bool = True

    # LLM (Grok via xAI)
    llm_provider: Literal["grok"] = "grok"
    grok_api_key: str | None = None
    grok_model: str = "grok-4.20-non-reasoning"
    grok_base_url: str = "api.x.ai"
    grok_timeout_seconds: float = 30.0
    grok_max_retries: int = 3
    grok_max_output_tokens: int = 800
    grok_temperature: float = 0.2
    grok_input_cost_per_million: float | None = None
    grok_output_cost_per_million: float | None = None

    # Embeddings
    embedding_provider: Literal["local", "xai"] = "local"
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_dimension: int = 384
    embedding_cache_dir: str = "/tmp/fastembed"
    xai_embedding_model: str | None = None

    # RAG
    rag_top_k: int = 5
    rag_min_similarity: float = 0.35
    rag_history_messages: int = 10
    chunk_size_chars: int = 1200
    chunk_overlap_chars: int = 200

    # Knowledge base files
    storage_dir: str = "./storage"
    max_upload_mb: int = 10

    # Billing
    payment_provider: Literal["test", "stripe"] = "test"
    stripe_secret_key: str | None = None
    stripe_webhook_secret: str | None = None
    test_webhook_secret: str = DEFAULT_TEST_WEBHOOK_SECRET
    stripe_price_starter: str | None = None
    stripe_price_professional: str | None = None
    stripe_price_business: str | None = None
    webhook_tolerance_seconds: int = 300
    # Lets a public demo run on the fake payment provider. Never enable this where real customers pay.
    allow_test_payments_in_production: bool = False

    # Idempotency
    idempotency_ttl_hours: int = 24

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            if value.strip().startswith("["):
                return json.loads(value)
            return [v.strip() for v in value.split(",") if v.strip()]
        return value

    @model_validator(mode="after")
    def check_production_safety(self) -> "Settings":
        """Refuse to start with a weak signing key, and in production with settings only safe on a laptop."""
        if len(self.jwt_secret_key) < 32:
            raise ValueError("JWT_SECRET_KEY must be at least 32 characters. Generate one with: "
                             'python -c "import secrets; print(secrets.token_urlsafe(48))"')
        if self.environment != "production":
            return self
        problems = []
        if self.jwt_secret_key == DEFAULT_JWT_SECRET:
            problems.append("JWT_SECRET_KEY must be a random value of at least 32 characters")
        if not self.cookie_secure:
            problems.append("COOKIE_SECURE must be true (cookies over HTTPS only)")
        if self.payment_provider == "test" and not self.allow_test_payments_in_production:
            problems.append("PAYMENT_PROVIDER=test lets anyone upgrade for free; use stripe "
                            "or set ALLOW_TEST_PAYMENTS_IN_PRODUCTION=true for a demo")
        if self.payment_provider == "test" and self.test_webhook_secret == DEFAULT_TEST_WEBHOOK_SECRET:
            problems.append("TEST_WEBHOOK_SECRET must be changed from its default")
        if problems:
            raise ValueError("Unsafe production settings: " + "; ".join(problems))
        return self

    @property
    def broker_url(self) -> str:
        return self.celery_broker_url or self.redis_url

    @property
    def result_backend(self) -> str:
        return self.celery_result_backend or self.redis_url

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
