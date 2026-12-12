import pytest
from pydantic import ValidationError
from app.core.config import Settings


def production_settings(**overrides):
    values = {
        "app_env": "production",
        "jwt_secret": "a-random-production-secret-that-is-long-enough-0123456789",
        "access_token_minutes": 15,
        "refresh_token_days": 30,
        "require_email_verification": True,
        "smtp_host": "smtp.example.test",
        "smtp_from_email": "noreply@example.test",
        "smtp_use_tls": True,
        "cors_origins": "https://app.example.test",
        "web_app_url": "https://app.example.test",
    }
    values.update(overrides)
    return Settings(**values)


def test_production_configuration_accepts_secure_origins_and_smtp():
    settings = production_settings()
    assert settings.allowed_origins == ["https://app.example.test"]
    assert settings.require_email_verification is True


def test_production_configuration_rejects_plaintext_smtp():
    with pytest.raises(ValidationError):
        production_settings(smtp_use_tls=False)


def test_production_configuration_rejects_http_origins():
    with pytest.raises(ValidationError):
        production_settings(cors_origins="http://app.example.test")


def test_render_postgres_urls_use_psycopg_driver():
    settings = Settings(database_url="postgresql://user:password@db.example.test:5432/krypta")
    assert settings.database_url.startswith("postgresql+psycopg://")


def test_legacy_postgres_urls_use_psycopg_driver():
    settings = Settings(database_url="postgres://user:password@db.example.test:5432/krypta")
    assert settings.database_url.startswith("postgresql+psycopg://")
