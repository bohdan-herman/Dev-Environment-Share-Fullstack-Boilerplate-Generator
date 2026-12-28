"""Testy klienta Claude API. Síť nahrazuje MockTransport – nic se neposílá ven."""

import json
import logging
from collections.abc import Callable, Iterator
from typing import Any

import httpx2
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field

from app.core.config import Settings
from app.core.errors import AppError, register_error_handlers
from app.modules.ai import client as ai_client
from app.modules.ai.client import (
    AiInvalidOutputError,
    AiKeyRejectedError,
    AiNoCreditError,
    AiNotConfiguredError,
    AiOutputError,
    AiOutputTruncatedError,
    AiOverloadedError,
    AiRateLimitError,
    AiRefusedError,
    AiRequestRejectedError,
    AiResult,
    AiTimeoutError,
    AiUnavailableError,
    AiUsage,
    ClaudeClient,
)

KEY = "sk-ant-tajny-testovaci-klic"
MODEL = "claude-sonnet-5-6"
VALID = '{"name": "Ukázka", "port": 8000}'

Handler = Callable[[httpx2.Request], httpx2.Response]


class Summary(BaseModel):
    name: str
    port: int = Field(ge=1, le=65535)


def make_settings(**values: Any) -> Settings:
    # CI běží s ENVIRONMENT=test, ve kterém se skutečná AI nikdy nepoužije.
    defaults = {"environment": "development", "anthropic_api_key": KEY}
    return Settings(_env_file=None, **(defaults | values))


def ask(handler: Handler, **values: Any) -> AiResult[Summary]:
    with ClaudeClient(make_settings(**values), transport=httpx2.MockTransport(handler)) as client:
        return client.generate(system="Jsi analytik.", prompt="Popiš projekt.", schema=Summary)


def sse(*events: dict[str, Any]) -> bytes:
    return "".join(
        f"event: {event['type']}\ndata: {json.dumps(event)}\n\n" for event in events
    ).encode()


def message_events(
    *blocks: dict[str, Any] | str,
    stop_reason: str | None = "end_turn",
    usage: dict[str, Any] | None = None,
    model: str = MODEL,
) -> list[dict[str, Any]]:
    """Události streamu tak, jak je posílá Claude API. Text je zkratka za textový blok."""
    events: list[dict[str, Any]] = [
        {
            "type": "message_start",
            "message": {
                "id": "msg_1",
                "type": "message",
                "role": "assistant",
                "model": model,
                "content": [],
                "stop_reason": None,
                "stop_sequence": None,
                "usage": {"input_tokens": 120, "output_tokens": 1},
            },
        }
    ]
    for index, block in enumerate(blocks):
        is_text = isinstance(block, str)
        start = {"type": "text", "text": ""} if is_text else block
        events.append({"type": "content_block_start", "index": index, "content_block": start})
        if is_text:
            delta = {"type": "text_delta", "text": block}
            events.append({"type": "content_block_delta", "index": index, "delta": delta})
        events.append({"type": "content_block_stop", "index": index})
    if stop_reason is not None:
        delta = {"stop_reason": stop_reason, "stop_sequence": None}
        events.append(
            {"type": "message_delta", "delta": delta, "usage": usage or {"output_tokens": 45}}
        )
        events.append({"type": "message_stop"})
    return events


def stream(*events: dict[str, Any]) -> Handler:
    return lambda _: httpx2.Response(
        200, headers={"content-type": "text/event-stream"}, content=sse(*events)
    )


def api_error(status: int, error_type: str) -> Handler:
    body = {"type": "error", "error": {"type": error_type, "message": "Internal detail"}}
    # retry-after-ms: opakování v SDK proběhne hned, test nečeká.
    return lambda _: httpx2.Response(status, headers={"retry-after-ms": "1"}, json=body)


# --- úspěch -----------------------------------------------------------------------------


def test_returns_validated_output_and_usage() -> None:
    result = ask(stream(*message_events(VALID)))

    assert result.output == Summary(name="Ukázka", port=8000)
    assert result.model == MODEL
    assert result.usage == AiUsage(input_tokens=120, output_tokens=45)


def test_request_contains_settings_and_schema() -> None:
    requests: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return stream(*message_events(VALID))(request)

    ask(handler, ai_model="claude-opus-5-6", ai_effort="low", ai_max_output_tokens=2000)

    [request] = requests
    body = json.loads(request.content)
    assert request.url.path == "/v1/messages"
    assert KEY in " ".join(request.headers.values())
    assert "server-side-fallback-2026-07-01" in request.headers["anthropic-beta"]
    assert body["fallbacks"] == "default"
    assert body["model"] == "claude-opus-5-6"
    assert body["max_tokens"] == 2000
    assert body["stream"] is True
    assert body["system"] == "Jsi analytik."
    assert body["messages"] == [{"role": "user", "content": "Popiš projekt."}]
    assert body["output_config"]["effort"] == "low"
    schema = body["output_config"]["format"]
    assert schema["type"] == "json_schema"
    assert set(schema["schema"]["properties"]) == {"name", "port"}
    assert schema["schema"]["additionalProperties"] is False
    # Tato nastavení nové modely odmítají chybou 400.
    assert not {"temperature", "top_p", "top_k", "thinking", "tool_choice"} & body.keys()


def test_thinking_block_is_ignored() -> None:
    thinking = {"type": "thinking", "thinking": "", "signature": "podpis"}

    assert ask(stream(*message_events(thinking, VALID))).output.port == 8000


def test_cached_tokens_are_counted_as_input() -> None:
    usage = {
        "input_tokens": 10,
        "cache_creation_input_tokens": 20,
        "cache_read_input_tokens": 30,
        "output_tokens": 5,
    }

    result = ask(stream(*message_events(VALID, usage=usage)))

    assert result.usage == AiUsage(input_tokens=60, output_tokens=5)


def fallback_usage() -> dict[str, Any]:
    empty_cache = {"cache_creation_input_tokens": 0, "cache_read_input_tokens": 0}
    return {
        "input_tokens": 100,
        "output_tokens": 40,
        "iterations": [
            {
                "type": "message",
                "model": MODEL,
                "input_tokens": 100,
                "output_tokens": 7,
                **empty_cache,
            },
            {
                "type": "fallback_message",
                "model": "claude-sonnet-5-5",
                "input_tokens": 100,
                "output_tokens": 40,
                **empty_cache,
            },
        ],
    }


FALLBACK_BLOCK = {
    "type": "fallback",
    "from": {"model": MODEL},
    "to": {"model": "claude-sonnet-5-5"},
}


@pytest.mark.parametrize(
    "blocks",
    [
        (FALLBACK_BLOCK, VALID),
        # Odmítnutí uprostřed: náhradní model naváže na rozepsaný text…
        (VALID[:12], FALLBACK_BLOCK, VALID[12:]),
        # …nebo odpoví celý znovu.
        (VALID[:12], FALLBACK_BLOCK, VALID),
    ],
)
def test_answer_of_fallback_model(blocks: tuple[Any, ...]) -> None:
    events = message_events(*blocks, usage=fallback_usage(), model="claude-sonnet-5-5")

    result = ask(stream(*events))

    assert result.output.port == 8000
    assert result.model == "claude-sonnet-5-5"
    # Počítají se oba pokusy, ne jen ten úspěšný.
    assert result.usage == AiUsage(input_tokens=200, output_tokens=47)


# --- chyby API --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("status", "error_type", "expected"),
    [
        (400, "invalid_request_error", AiRequestRejectedError),
        (401, "authentication_error", AiKeyRejectedError),
        (402, "billing_error", AiNoCreditError),
        (403, "permission_error", AiKeyRejectedError),
        (404, "not_found_error", AiRequestRejectedError),
        (413, "request_too_large", AiRequestRejectedError),
        (429, "rate_limit_error", AiRateLimitError),
        (500, "api_error", AiUnavailableError),
        (503, "neznamy_druh", AiUnavailableError),
        (504, "timeout_error", AiTimeoutError),
        (529, "overloaded_error", AiOverloadedError),
        # Bez známého druhu rozhoduje stavový kód.
        (429, "neznamy_druh", AiRateLimitError),
    ],
)
def test_api_error_is_translated(status: int, error_type: str, expected: type[AppError]) -> None:
    with pytest.raises(AppError) as caught:
        ask(api_error(status, error_type))

    assert type(caught.value) is expected
    # Text od API je jen v logu, uživatel vidí českou zprávu.
    assert "Internal detail" not in caught.value.message
    assert caught.value.details is None


@pytest.mark.parametrize(
    ("error_type", "expected"),
    [
        ("overloaded_error", AiOverloadedError),
        ("rate_limit_error", AiRateLimitError),
        ("api_error", AiUnavailableError),
    ],
)
def test_error_in_the_middle_of_stream(error_type: str, expected: type[AppError]) -> None:
    """Uprostřed streamu je stav odpovědi 200, chyba se pozná jen podle druhu."""
    error = {"type": "error", "error": {"type": error_type, "message": "Internal detail"}}

    with pytest.raises(AppError) as caught:
        ask(stream(*message_events(VALID)[:3], error))

    assert type(caught.value) is expected


def test_temporary_error_is_retried() -> None:
    calls = 0

    def handler(request: httpx2.Request) -> httpx2.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return api_error(529, "overloaded_error")(request)
        return stream(*message_events(VALID))(request)

    assert ask(handler).output.port == 8000
    assert calls == 2


def test_rejected_key_is_not_retried() -> None:
    calls = 0

    def handler(request: httpx2.Request) -> httpx2.Response:
        nonlocal calls
        calls += 1
        return api_error(401, "authentication_error")(request)

    with pytest.raises(AiKeyRejectedError):
        ask(handler)
    assert calls == 1


@pytest.mark.parametrize(
    ("network_error", "expected"),
    [
        (httpx2.ConnectError("odmítnuto"), AiUnavailableError),
        (httpx2.ReadTimeout("pomalé"), AiTimeoutError),
    ],
)
def test_network_error(
    monkeypatch: pytest.MonkeyPatch, network_error: Exception, expected: type[AppError]
) -> None:
    monkeypatch.setattr("time.sleep", lambda _: None)

    def handler(_: httpx2.Request) -> httpx2.Response:
        raise network_error

    with pytest.raises(AppError) as caught:
        ask(handler)

    assert type(caught.value) is expected


def test_repeated_attempts_share_one_time_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    now = 1000.0
    calls = 0
    monkeypatch.setattr(ai_client.time, "monotonic", lambda: now)
    monkeypatch.setattr("time.sleep", lambda _: None)

    def handler(_: httpx2.Request) -> httpx2.Response:
        nonlocal now, calls
        calls += 1
        now += 61
        raise httpx2.ReadTimeout("pomalé")

    with pytest.raises(AiTimeoutError):
        ask(handler, ai_timeout_seconds=60)
    assert calls == 1


def test_total_time_is_limited_even_when_server_sends_pings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Prázdné zprávy udržují spojení, celkový čas se ale nesmí překročit."""
    now = 1000.0
    monkeypatch.setattr(ai_client.time, "monotonic", lambda: now)
    sent = 0

    class Pings(httpx2.SyncByteStream):
        def __iter__(self) -> Iterator[bytes]:
            nonlocal now, sent
            yield sse(message_events(VALID)[0])
            for _ in range(100):
                now += 15
                sent += 1
                yield sse({"type": "ping"})

    with pytest.raises(AiTimeoutError):
        ask(
            lambda _: httpx2.Response(
                200, headers={"content-type": "text/event-stream"}, stream=Pings()
            ),
            ai_timeout_seconds=60,
        )
    assert sent == 5


# --- nepoužitelná odpověď ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("stop_reason", "text", "expected"),
    [
        ("refusal", "", AiRefusedError),
        # Useknutý JSON se nesmí hlásit jako chybné schéma.
        ("max_tokens", VALID[:15], AiOutputTruncatedError),
        ("model_context_window_exceeded", VALID[:15], AiOutputTruncatedError),
        ("schema_enforcement_failed", VALID[:15], AiInvalidOutputError),
        ("end_turn", "", AiInvalidOutputError),
        ("end_turn", "To není JSON.", AiInvalidOutputError),
        ("end_turn", '{"name": "Ukázka"}', AiInvalidOutputError),
        ("end_turn", '{"name": "Ukázka", "port": 99999}', AiInvalidOutputError),
    ],
)
def test_unusable_output(stop_reason: str, text: str, expected: type[AiOutputError]) -> None:
    with pytest.raises(AiOutputError) as caught:
        ask(stream(*message_events(text, stop_reason=stop_reason)))

    assert type(caught.value) is expected
    # I nepovedená odpověď stála tokeny.
    assert caught.value.usage == AiUsage(input_tokens=120, output_tokens=45)


def test_answer_without_any_text() -> None:
    with pytest.raises(AiInvalidOutputError):
        ask(stream(*message_events()))


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"event: message_start\ndata: {neni json\n\n",
        sse(*message_events(VALID, stop_reason=None)),
    ],
    ids=["prazdny", "poskozeny", "predcasne-ukonceny"],
)
def test_broken_stream(content: bytes) -> None:
    with pytest.raises(AiUnavailableError):
        ask(
            lambda _: httpx2.Response(
                200, headers={"content-type": "text/event-stream"}, content=content
            )
        )


# --- klíč -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "settings",
    [
        Settings(_env_file=None, environment="development", anthropic_api_key=None),
        Settings(_env_file=None, environment="test", anthropic_api_key=KEY),
    ],
    ids=["bez-klice", "testovaci-prostredi"],
)
def test_client_is_not_created_without_usable_key(settings: Settings) -> None:
    with pytest.raises(AiNotConfiguredError):
        ClaudeClient(settings)


@pytest.mark.parametrize(
    "handler",
    [stream(*message_events(VALID)), api_error(401, "authentication_error")],
    ids=["uspech", "chyba"],
)
def test_key_is_not_logged(caplog: pytest.LogCaptureFixture, handler: Handler) -> None:
    caplog.set_level(logging.DEBUG)

    try:
        ask(handler)
    except AppError as exc:
        logging.getLogger("test").error("Analýza selhala", exc_info=exc)

    assert "Claude API" in caplog.text
    assert KEY not in caplog.text


def test_invalid_answer_is_not_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)

    with pytest.raises(AiInvalidOutputError):
        ask(stream(*message_events('{"name": "Tajný obsah", "port": 99999}')))

    assert "neodpovídá schématu: port" in caplog.text
    assert "Tajný obsah" not in caplog.text


def test_error_has_uniform_format_in_api_response() -> None:
    app = FastAPI()
    register_error_handlers(app)

    @app.get("/analyza")
    def analyse() -> None:
        ask(api_error(401, "authentication_error"))

    response = TestClient(app).get("/analyza")

    assert response.status_code == 503
    assert response.json() == {
        "error": {
            "code": "ai_key_rejected",
            "message": "AI analýza teď není dostupná kvůli nastavení serveru.",
            "details": None,
        }
    }
    assert KEY not in response.text
