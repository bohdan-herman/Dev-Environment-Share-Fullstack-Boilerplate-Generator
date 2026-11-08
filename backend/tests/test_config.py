"""Testy načítání konfigurace z proměnných prostředí."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings


def test_default_values(monkeypatch: pytest.MonkeyPatch) -> None:
    # Výchozí hodnoty se ověřují bez vlivu proměnných prostředí (např. v CI).
    for field in Settings.model_fields:
        monkeypatch.delenv(field.upper(), raising=False)

    settings = Settings(_env_file=None)

    assert settings.environment == "development"
    assert settings.debug is False
    assert settings.api_prefix == "/api"
    assert settings.cors_origins == ["http://localhost:5173"]


def test_values_are_loaded_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_NAME", "Testovací aplikace")
    monkeypatch.setenv("DEBUG", "true")
    monkeypatch.setenv("CORS_ORIGINS", '["https://a.example", "https://b.example"]')

    settings = Settings(_env_file=None)

    assert settings.app_name == "Testovací aplikace"
    assert settings.debug is True
    assert settings.cors_origins == ["https://a.example", "https://b.example"]


def test_invalid_environment_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "neznamy")

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_get_settings_returns_cached_instance() -> None:
    assert get_settings() is get_settings()
