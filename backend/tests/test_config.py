import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_cors_origins_accepts_comma_separated_env(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:8080, http://localhost:5173")
    assert Settings().cors_origins == ["http://localhost:8080", "http://localhost:5173"]


def test_cors_origins_accepts_json_list(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", '["https://app.example.com"]')
    assert Settings().cors_origins == ["https://app.example.com"]


def test_production_refuses_unsafe_defaults(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("JWT_SECRET_KEY", "change-me-in-production-at-least-32-characters")
    monkeypatch.setenv("COOKIE_SECURE", "false")
    monkeypatch.setenv("TEST_WEBHOOK_SECRET", "test-webhook-secret")
    monkeypatch.setenv("PAYMENT_PROVIDER", "test")
    with pytest.raises(ValidationError) as exc:
        Settings()
    message = str(exc.value)
    assert "JWT_SECRET_KEY" in message and "COOKIE_SECURE" in message and "PAYMENT_PROVIDER" in message


def test_production_accepts_safe_settings(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("JWT_SECRET_KEY", "x" * 48)
    monkeypatch.setenv("COOKIE_SECURE", "true")
    monkeypatch.setenv("PAYMENT_PROVIDER", "stripe")
    assert Settings().environment == "production"


def test_empty_or_short_jwt_secret_is_refused_everywhere(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "development")
    for value in ("short", "x" * 31):
        monkeypatch.setenv("JWT_SECRET_KEY", value)
        with pytest.raises(ValidationError, match="at least 32 characters"):
            Settings()


def test_empty_values_in_env_fall_back_to_defaults(monkeypatch):
    # .env.example leaves optional values blank; docker compose passes them as empty strings.
    for key in ("GROK_INPUT_COST_PER_MILLION", "GROK_OUTPUT_COST_PER_MILLION", "GROK_API_KEY", "XAI_EMBEDDING_MODEL",
                "STRIPE_SECRET_KEY"):
        monkeypatch.setenv(key, "")
    s = Settings()
    assert s.grok_input_cost_per_million is None and s.grok_output_cost_per_million is None
    assert s.grok_api_key is None and s.stripe_secret_key is None
