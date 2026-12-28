"""Zprávy k chybám, se kterými může analýza skončit.

V databázi je jen kód chyby, zpráva pro uživatele se doplní až v odpovědi API.
"""

from dataclasses import dataclass

from app.modules.ai import client

ERROR_INTERRUPTED = "analysis_interrupted"
ERROR_PROJECT_DELETED = "project_deleted"
ERROR_INTERNAL = "internal_error"

ERROR_MESSAGES: dict[str, str] = {
    ERROR_INTERRUPTED: "Analýzu přerušil restart serveru. Spusťte ji prosím znovu.",
    ERROR_PROJECT_DELETED: "Projekt byl mezitím smazán.",
    ERROR_INTERNAL: "Při analýze došlo k neočekávané chybě. Zkuste to prosím znovu.",
} | {
    error.code: error.message
    for error in (
        client.AiNotConfiguredError,
        client.AiKeyRejectedError,
        client.AiNoCreditError,
        client.AiRateLimitError,
        client.AiOverloadedError,
        client.AiUnavailableError,
        client.AiTimeoutError,
        client.AiRequestRejectedError,
        client.AiRefusedError,
        client.AiOutputTruncatedError,
        client.AiInvalidOutputError,
    )
}


@dataclass(frozen=True)
class AnalysisFailure:
    code: str
    message: str

    @classmethod
    def from_code(cls, code: str) -> "AnalysisFailure":
        return cls(code, ERROR_MESSAGES.get(code, ERROR_MESSAGES[ERROR_INTERNAL]))
