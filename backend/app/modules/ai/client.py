"""Klient Claude API – pošle zadání a vrátí odpověď ověřenou podle schématu.

Chyby se převádějí na chyby aplikace s jednotným formátem:

- není nastavený klíč (nebo běží testy)     → 503 ai_not_configured
- neplatný klíč nebo chybějící oprávnění    → 503 ai_key_rejected
- vyčerpaný kredit                          → 503 ai_no_credit
- limit požadavků                           → 503 ai_rate_limited
- přetížené Claude API                      → 503 ai_overloaded
- Claude API neodpovídá / vrátí chybu 5xx   → 502 ai_unavailable
- odpověď nepřišla včas                     → 504 ai_timeout
- API odmítlo tvar požadavku (např. model)  → 502 ai_request_rejected
- model odmítl odpovědět                    → 422 ai_refused
- odpověď se nevešla do limitu              → 502 ai_output_truncated
- odpověď neodpovídá schématu               → 502 ai_invalid_output

Dočasné chyby (limit, přetížení, výpadek spojení) zkouší opakovat už samotné SDK.
"""

import logging
import math
import time
from collections.abc import Iterator
from dataclasses import dataclass
from types import TracebackType
from typing import Any, Self

import anthropic
import httpx2
from anthropic.types.beta import BetaMessage, BetaUsage
from pydantic import BaseModel, ValidationError

from app.core.config import Settings, get_settings
from app.core.errors import AppError, ServiceUnavailableError

logger = logging.getLogger("app.ai")

CONNECT_TIMEOUT_SECONDS = 10.0
# Když model zadání odmítne z bezpečnostních důvodů, API ho samo zkusí na náhradním modelu.
FALLBACK_BETA = "server-side-fallback-2026-07-01"
MAX_LOGGED_MESSAGE = 300


@dataclass(frozen=True)
class AiUsage:
    """Spotřeba tokenů – podle ní se počítá cena."""

    input_tokens: int = 0
    output_tokens: int = 0


@dataclass(frozen=True)
class AiResult[T: BaseModel]:
    output: T
    # Model, který skutečně odpověděl (může to být náhradní model).
    model: str
    usage: AiUsage


class AiNotConfiguredError(ServiceUnavailableError):
    code = "ai_not_configured"
    message = "AI analýza není na tomto serveru zapnutá."


class AiKeyRejectedError(ServiceUnavailableError):
    code = "ai_key_rejected"
    message = "AI analýza teď není dostupná kvůli nastavení serveru."


class AiNoCreditError(ServiceUnavailableError):
    code = "ai_no_credit"
    message = "AI analýza teď není dostupná, server vyčerpal kredit."


class AiRateLimitError(ServiceUnavailableError):
    code = "ai_rate_limited"
    message = "AI má teď příliš mnoho požadavků. Zkuste to prosím za chvíli."


class AiOverloadedError(ServiceUnavailableError):
    code = "ai_overloaded"
    message = "AI je momentálně přetížená. Zkuste to prosím za chvíli."


class AiUnavailableError(AppError):
    status_code = 502
    code = "ai_unavailable"
    message = "AI je momentálně nedostupná. Zkuste to prosím později."


class AiTimeoutError(AppError):
    status_code = 504
    code = "ai_timeout"
    message = "AI neodpověděla včas. Zkuste to prosím znovu."


class AiRequestRejectedError(AppError):
    status_code = 502
    code = "ai_request_rejected"
    message = "AI nedokázala požadavek zpracovat."


class AiOutputError(AppError):
    """Model odpověděl, ale odpověď nejde použít. Tokeny se přesto spotřebovaly."""

    status_code = 502

    def __init__(self, usage: AiUsage | None = None) -> None:
        super().__init__()
        self.usage = usage or AiUsage()


class AiRefusedError(AiOutputError):
    status_code = 422
    code = "ai_refused"
    message = "AI odmítla tento repozitář zpracovat."


class AiOutputTruncatedError(AiOutputError):
    code = "ai_output_truncated"
    message = "Odpověď AI byla příliš dlouhá a nedokončila se. Zkuste to prosím znovu."


class AiInvalidOutputError(AiOutputError):
    code = "ai_invalid_output"
    message = "AI vrátila neplatnou odpověď. Zkuste to prosím znovu."


# Chyba uprostřed streamu přijde se stavem 200, proto má přednost druh chyby v odpovědi.
ERRORS_BY_TYPE: dict[str, type[AppError]] = {
    "authentication_error": AiKeyRejectedError,
    "permission_error": AiKeyRejectedError,
    "billing_error": AiNoCreditError,
    "rate_limit_error": AiRateLimitError,
    "overloaded_error": AiOverloadedError,
    "timeout_error": AiTimeoutError,
    "invalid_request_error": AiRequestRejectedError,
    "not_found_error": AiRequestRejectedError,
    "request_too_large": AiRequestRejectedError,
}
ERRORS_BY_STATUS: dict[int, type[AppError]] = {
    400: AiRequestRejectedError,
    401: AiKeyRejectedError,
    402: AiNoCreditError,
    403: AiKeyRejectedError,
    404: AiRequestRejectedError,
    413: AiRequestRejectedError,
    422: AiRequestRejectedError,
    429: AiRateLimitError,
    504: AiTimeoutError,
    529: AiOverloadedError,
}


def _translate_error(exc: anthropic.AnthropicError) -> AppError:
    """Převede chybu SDK na chybu aplikace. Podrobnosti patří jen do logu serveru."""
    if isinstance(exc, anthropic.APITimeoutError):
        logger.warning("Claude API neodpovědělo včas")
        return AiTimeoutError()
    if isinstance(exc, anthropic.APIStatusError):
        logger.error(
            "Claude API vrátilo chybu: stav=%s druh=%s požadavek=%s zpráva=%s",
            exc.status_code,
            exc.type,
            exc.request_id,
            (exc.api_message or "")[:MAX_LOGGED_MESSAGE],
        )
        error = ERRORS_BY_TYPE.get(exc.type or "") or ERRORS_BY_STATUS.get(exc.status_code)
        return (error or AiUnavailableError)()
    logger.warning("Spojení s Claude API selhalo: %s", type(exc).__name__)
    return AiUnavailableError()


def _usage(usage: BetaUsage) -> AiUsage:
    """Sečte tokeny všech pokusů (při odmítnutí odpovídá ještě náhradní model)."""
    attempts: list[Any] = [
        item for item in usage.iterations or [] if item.type in {"message", "fallback_message"}
    ] or [usage]
    return AiUsage(
        input_tokens=sum(
            item.input_tokens
            + (item.cache_creation_input_tokens or 0)
            + (item.cache_read_input_tokens or 0)
            for item in attempts
        ),
        output_tokens=sum(item.output_tokens for item in attempts),
    )


def _parse_output[T: BaseModel](message: BetaMessage, schema: type[T]) -> T:
    """Zkontroluje, že odpověď je celá, a ověří ji podle schématu."""
    usage = _usage(message.usage)
    if message.stop_reason is None:
        # Spojení skončilo dřív, než model odpověď dokončil.
        raise AiUnavailableError()
    if message.stop_reason == "refusal":
        raise AiRefusedError(usage)
    if message.stop_reason in {"max_tokens", "model_context_window_exceeded"}:
        raise AiOutputTruncatedError(usage)
    if message.stop_reason != "end_turn":
        raise AiInvalidOutputError(usage)

    texts = [block.text for block in message.content if block.type == "text"]
    # Odpověď je v posledním bloku. Když po odmítnutí uprostřed odpovědi pokračoval
    # náhradní model, může být rozdělená do více bloků.
    for text in dict.fromkeys(["".join(texts[-1:]), "".join(texts)]):
        try:
            return schema.model_validate_json(text)
        except ValidationError as exc:
            # Do logu jen místa chyb, ne obsah odpovědi.
            fields = [".".join(map(str, err["loc"])) or "(celek)" for err in exc.errors()]
            logger.warning("Odpověď AI neodpovídá schématu: %s", ", ".join(fields[:10]))
    raise AiInvalidOutputError(usage)


class _DeadlineStream(httpx2.SyncByteStream):
    """Tělo odpovědi s celkovým časovým limitem.

    Claude API během čekání posílá prázdné zprávy (ping), takže běžný limit na čtení by
    nikdy nevypršel.
    """

    def __init__(self, stream: httpx2.SyncByteStream, deadline: float) -> None:
        self._stream = stream
        self._deadline = deadline

    def __iter__(self) -> Iterator[bytes]:
        for chunk in self._stream:
            if time.monotonic() > self._deadline:
                raise httpx2.ReadTimeout("Vypršel celkový čas na odpověď.")
            yield chunk

    def close(self) -> None:
        self._stream.close()


class ClaudeClient:
    """Tenká vrstva nad oficiálním SDK."""

    def __init__(
        self, settings: Settings, *, transport: httpx2.BaseTransport | None = None
    ) -> None:
        """transport nahrazuje síť v testech."""
        if not settings.ai_available or settings.anthropic_api_key is None:
            raise AiNotConfiguredError()
        self._settings = settings
        timeout = httpx2.Timeout(settings.ai_timeout_seconds, connect=CONNECT_TIMEOUT_SECONDS)
        # Do kdy musí být hotová celá analýza, i s opakovanými pokusy SDK.
        self._deadline = math.inf
        options: dict[str, Any] = {"transport": transport} if transport else {}
        self._sdk = anthropic.Anthropic(
            api_key=settings.anthropic_api_key.get_secret_value(),
            timeout=timeout,
            http_client=anthropic.DefaultHttpxClient(
                timeout=timeout,
                event_hooks={
                    "request": [self._check_deadline],
                    "response": [self._limit_total_time],
                },
                **options,
            ),
        )

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self._sdk.close()

    def _check_deadline(self, _: httpx2.Request) -> None:
        if time.monotonic() > self._deadline:
            raise httpx2.ReadTimeout("Na další pokus už nezbývá čas.")

    def _limit_total_time(self, response: httpx2.Response) -> None:
        assert isinstance(response.stream, httpx2.SyncByteStream)
        response.stream = _DeadlineStream(response.stream, self._deadline)

    def generate[T: BaseModel](self, *, system: str, prompt: str, schema: type[T]) -> AiResult[T]:
        """Pošle zadání a vrátí odpověď jako objekt podle schématu."""
        start = time.perf_counter()
        self._deadline = time.monotonic() + self._settings.ai_timeout_seconds
        json_schema = anthropic.transform_schema(schema)
        try:
            # Streamování drží spojení živé i u dlouhé odpovědi.
            with self._sdk.beta.messages.stream(
                model=self._settings.ai_model,
                max_tokens=self._settings.ai_max_output_tokens,
                system=system,
                messages=[{"role": "user", "content": prompt}],
                output_config={
                    "effort": self._settings.ai_effort,
                    # Schéma ověřuje až _parse_output, aby se u useknuté odpovědi poznala příčina.
                    "format": {"type": "json_schema", "schema": json_schema},
                },
                betas=[FALLBACK_BETA],
                fallbacks="default",
            ) as stream:
                message = stream.get_final_message()
        except anthropic.AnthropicError as exc:
            raise _translate_error(exc) from exc
        except (AssertionError, ValueError) as exc:
            # Prázdný nebo poškozený stream SDK nehlásí vlastní chybou.
            logger.warning("Claude API vrátilo nečitelnou odpověď: %s", type(exc).__name__)
            raise AiUnavailableError() from exc

        usage = _usage(message.usage)
        logger.info(
            "Claude API: model=%s stav=%s vstup=%d výstup=%d tokenů (%.1f s)",
            message.model,
            message.stop_reason,
            usage.input_tokens,
            usage.output_tokens,
            time.perf_counter() - start,
        )
        return AiResult(output=_parse_output(message, schema), model=message.model, usage=usage)


def create_ai_client(settings: Settings | None = None) -> ClaudeClient:
    """Klient pro jednu analýzu, používá se s `with`.

    S AI_FAKE=true vrací falešnou AI pro testy a ukázky bez klíče.
    """
    settings = settings or get_settings()
    if settings.ai_fake:
        from app.modules.ai.fake import FakeClaudeClient

        return FakeClaudeClient()  # type: ignore[return-value]
    return ClaudeClient(settings)
