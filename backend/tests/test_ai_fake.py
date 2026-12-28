"""Testy falešné AI (AI_FAKE=true)."""

import inspect
import socket
from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.modules.ai.client import (
    AiInvalidOutputError,
    AiKeyRejectedError,
    AiNotConfiguredError,
    AiOutputError,
    AiOutputTruncatedError,
    AiOverloadedError,
    AiRateLimitError,
    AiRefusedError,
    AiTimeoutError,
    AiUnavailableError,
    ClaudeClient,
    create_ai_client,
)
from app.modules.ai.fake import (
    FAKE_ERRORS,
    FAKE_MODEL,
    FAKE_RESULTS,
    FAKE_USAGE,
    FakeClaudeClient,
)
from app.modules.ai.result import AnalysisResult
from app.modules.projects.github_fake import FAKE_FILES

NODE_PROMPT = 'Soubor package.json:\n{"dependencies": {"express": "^5.0.0"}}'
REACT_PROMPT = 'Soubor package.json:\n{"dependencies": {"react": "^19.0.0"}}'
PYTHON_PROMPT = "Soubor requirements.txt:\nfastapi\nuvicorn"


def fake_settings(**values: Any) -> Settings:
    return Settings(_env_file=None, ai_fake=True, **values)


def ask(prompt: str) -> AnalysisResult:
    with create_ai_client(fake_settings()) as client:
        return client.generate(system="Zadání", prompt=prompt, schema=AnalysisResult).output


# --- výběr klienta ----------------------------------------------------------------------


@pytest.mark.parametrize("environment", ["development", "test"])
def test_fake_client_works_without_key(environment: str) -> None:
    client = create_ai_client(fake_settings(environment=environment))

    assert isinstance(client, FakeClaudeClient)


def test_fake_has_priority_over_real_key() -> None:
    """Se zapnutou falešnou AI se nic neplatí, ani když je v .env klíč."""
    client = create_ai_client(fake_settings(anthropic_api_key="sk-ant-test"))

    assert isinstance(client, FakeClaudeClient)


def test_real_client_is_used_by_default() -> None:
    settings = Settings(
        _env_file=None, environment="development", anthropic_api_key="sk-ant-test", ai_fake=False
    )

    with create_ai_client(settings) as client:
        assert isinstance(client, ClaudeClient)


def test_client_uses_application_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(AiNotConfiguredError):
        create_ai_client()

    monkeypatch.setattr(get_settings(), "ai_fake", True)

    assert isinstance(create_ai_client(), FakeClaudeClient)


def test_fake_has_same_interface_as_real_client() -> None:
    def public_methods(cls: type) -> dict[str, inspect.Signature]:
        return {
            name: inspect.signature(method)
            for name, method in inspect.getmembers(cls, inspect.isfunction)
            if not name.startswith("_") or name in {"__enter__", "__exit__"}
        }

    def shape(cls: type) -> dict[str, list[tuple[str, Any]]]:
        return {
            name: [(item.name, item.kind) for item in signature.parameters.values()]
            for name, signature in public_methods(cls).items()
        }

    assert shape(FakeClaudeClient) == shape(ClaudeClient)


# --- výsledky ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("prompt", "project_type", "port"),
    [
        (NODE_PROMPT, "nodejs", 3000),
        (PYTHON_PROMPT, "python", 8000),
        (REACT_PROMPT, "react", 5173),
        # Jen zmínka o Reactu v textu z projektu React nedělá.
        (NODE_PROMPT + "\nREADME: API pro react aplikaci", "nodejs", 3000),
    ],
)
def test_result_by_project_type(prompt: str, project_type: str, port: int) -> None:
    result = ask(prompt)

    assert result.project_type == project_type
    assert result.services[0].port == port


def test_result_for_fake_github_repository() -> None:
    """Falešný GitHub a falešná AI spolu dávají smysluplný celek."""
    prompt = "\n".join(f"{path}:\n{content.decode()}" for path, content in FAKE_FILES.items())

    assert ask(prompt).project_type == "python"


def test_result_is_always_the_same() -> None:
    first = ask(NODE_PROMPT)
    first.technologies.append("změna")

    assert ask(NODE_PROMPT).technologies == ["Node.js", "Express"]


def test_result_contains_model_and_usage() -> None:
    with create_ai_client(fake_settings()) as client:
        result = client.generate(system="Zadání", prompt=PYTHON_PROMPT, schema=AnalysisResult)

    assert result.model == FAKE_MODEL
    assert result.usage == FAKE_USAGE


def test_all_results_have_the_same_fields() -> None:
    [fields] = {tuple(result) for result in FAKE_RESULTS.values()}

    assert "description" in fields


def test_outdated_sample_data_are_detected() -> None:
    class NewSchema(BaseModel):
        nove_pole: str

    with (
        pytest.raises(ValidationError, match="nove_pole"),
        create_ai_client(fake_settings()) as client,
    ):
        client.generate(system="Zadání", prompt=PYTHON_PROMPT, schema=NewSchema)


def test_no_network_is_used(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*_: Any, **__: Any) -> None:
        raise AssertionError("Falešná AI nesmí používat síť.")

    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)

    assert ask(PYTHON_PROMPT).project_type == "python"


# --- řízené chyby -----------------------------------------------------------------------

EXPECTED_ERRORS: dict[str, type[AppError]] = {
    "klic": AiKeyRejectedError,
    "limit": AiRateLimitError,
    "pretizeni": AiOverloadedError,
    "vypadek": AiUnavailableError,
    "timeout": AiTimeoutError,
    "odmitnuti": AiRefusedError,
    "useknuto": AiOutputTruncatedError,
    "neplatne": AiInvalidOutputError,
}


@pytest.mark.parametrize(("name", "expected"), EXPECTED_ERRORS.items())
def test_error_by_repository_name(name: str, expected: type[AppError]) -> None:
    with pytest.raises(AppError) as caught:
        ask(f"Repozitář: e2e-test/ai-chyba-{name}\n{PYTHON_PROMPT}")

    assert type(caught.value) is expected
    if isinstance(caught.value, AiOutputError):
        assert caught.value.usage == FAKE_USAGE


def test_every_fake_error_is_tested() -> None:
    assert EXPECTED_ERRORS.keys() == FAKE_ERRORS.keys()


def test_similar_repository_name_is_not_an_error() -> None:
    assert ask(f"Repozitář: e2e-test/ai-chyba-jina\n{PYTHON_PROMPT}").project_type == "python"


def test_first_time_error_then_success() -> None:
    first, second = (
        f"Repozitář e2e-test/ai-chyba-poprve-{name}\n{NODE_PROMPT}" for name in ("a", "b")
    )
    with pytest.raises(AiOverloadedError):
        ask(first)

    assert ask(first).project_type == "nodejs"
    # Každý repozitář má svůj první pokus.
    with pytest.raises(AiOverloadedError):
        ask(second)
