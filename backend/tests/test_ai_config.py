"""Testy nastavení Claude API."""

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import ROOT_DIR, Settings, get_settings

KEY = "sk-ant-testovaci-klic"
AI_VARIABLES = (
    "ANTHROPIC_API_KEY",
    "AI_MODEL",
    "AI_EFFORT",
    "AI_MAX_OUTPUT_TOKENS",
    "AI_TIMEOUT_SECONDS",
    "AI_MAX_ANALYSES_PER_MONTH",
    "AI_FAKE",
)


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (*AI_VARIABLES, "ENVIRONMENT"):
        monkeypatch.delenv(name, raising=False)


def make_settings(**values: object) -> Settings:
    return Settings(_env_file=None, **values)


def production(**values: object) -> Settings:
    return make_settings(
        environment="production", jwt_secret_key="x" * 40, refresh_cookie_secure=True, **values
    )


def test_default_values() -> None:
    settings = make_settings()

    assert settings.anthropic_api_key is None
    assert settings.ai_model == "claude-sonnet-5-6"
    assert settings.ai_effort == "medium"
    assert settings.ai_max_output_tokens == 16_000
    assert settings.ai_timeout_seconds == 180
    assert settings.ai_max_analyses_per_month == 5
    assert settings.ai_fake is False


def test_values_are_loaded_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", f" {KEY} ")
    monkeypatch.setenv("AI_MODEL", "claude-haiku-5-5")
    monkeypatch.setenv("AI_EFFORT", "low")
    monkeypatch.setenv("AI_MAX_OUTPUT_TOKENS", "8000")
    monkeypatch.setenv("AI_TIMEOUT_SECONDS", "60")
    monkeypatch.setenv("AI_FAKE", "true")

    settings = make_settings()

    assert settings.anthropic_api_key is not None
    assert settings.anthropic_api_key.get_secret_value() == KEY
    assert settings.ai_model == "claude-haiku-5-5"
    assert settings.ai_effort == "low"
    assert settings.ai_max_output_tokens == 8_000
    assert settings.ai_timeout_seconds == 60
    assert settings.ai_fake is True


@pytest.mark.parametrize("value", ["", "   "])
def test_empty_key_means_not_configured(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", value)

    settings = make_settings()

    assert settings.anthropic_api_key is None
    assert settings.ai_available is False


@pytest.mark.parametrize(
    ("values", "available"),
    [
        ({}, False),
        ({"anthropic_api_key": KEY}, True),
        ({"ai_fake": True}, True),
        # V testech se skutečný klíč (třeba z .env) nepoužije – volání stojí peníze.
        ({"environment": "test", "anthropic_api_key": KEY}, False),
        ({"environment": "test", "ai_fake": True}, True),
    ],
)
def test_ai_available(values: dict[str, object], available: bool) -> None:
    assert make_settings(**values).ai_available is available


@pytest.mark.parametrize(
    "values",
    [
        {"ai_effort": "nejvyssi"},
        {"ai_model": ""},
        {"ai_max_output_tokens": 0},
        {"ai_max_output_tokens": 1_000_000},
        {"ai_timeout_seconds": 0},
        {"ai_max_analyses_per_month": 0},
    ],
)
def test_invalid_values_are_rejected(values: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        make_settings(**values)


def test_key_is_hidden_in_settings_output() -> None:
    settings = make_settings(anthropic_api_key=KEY)

    assert KEY not in repr(settings)
    assert KEY not in str(settings.model_dump())
    assert KEY not in settings.model_dump_json()


def test_fake_ai_is_forbidden_in_production() -> None:
    with pytest.raises(ValidationError, match="AI_FAKE"):
        production(ai_fake=True)


def test_production_runs_with_and_without_key() -> None:
    assert production().ai_available is False
    assert production(anthropic_api_key=KEY).ai_available is True


def test_application_starts_without_key(client: TestClient) -> None:
    assert get_settings().anthropic_api_key is None
    assert client.get("/api/health").status_code == 200


def test_env_example_contains_valid_ai_settings() -> None:
    """Vzor .env.example obsahuje všechny proměnné AI a jde z něj načíst nastavení."""
    path = ROOT_DIR / ".env.example"
    text = path.read_text(encoding="utf-8")

    for name in AI_VARIABLES:
        assert f"\n{name}=" in text
    settings = Settings(_env_file=path)
    assert settings.anthropic_api_key is None
    assert settings.ai_model == make_settings().ai_model
