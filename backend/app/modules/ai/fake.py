"""Falešná AI pro testy a ukázky bez klíče a bez internetu.

Zapíná se proměnnou AI_FAKE=true (v produkci zakázáno). Místo volání Claude API vrací
pevně dané výsledky – testy tak nic nestojí a dopadnou pokaždé stejně.

- typ projektu se pozná podle souborů v zadání: package.json s Reactem → React,
  package.json → Node.js, všechno ostatní → Python,
- repozitář s názvem "ai-chyba-…" skončí danou chybou (viz FAKE_ERRORS), např.
  "ai-chyba-odmitnuti",
- "ai-chyba-poprve-…" selže jen napoprvé, opakovaná analýza téhož repozitáře se povede.
"""

import json
import re
from collections.abc import Callable
from types import TracebackType
from typing import Any, Self

from pydantic import BaseModel

from app.core.errors import AppError
from app.modules.ai.client import (
    AiInvalidOutputError,
    AiKeyRejectedError,
    AiOutputTruncatedError,
    AiOverloadedError,
    AiRateLimitError,
    AiRefusedError,
    AiResult,
    AiTimeoutError,
    AiUnavailableError,
    AiUsage,
)

FAKE_MODEL = "falesna-ai"
FAKE_USAGE = AiUsage(input_tokens=1200, output_tokens=350)

FAKE_ERRORS: dict[str, Callable[[], AppError]] = {
    "klic": AiKeyRejectedError,
    "limit": AiRateLimitError,
    "pretizeni": AiOverloadedError,
    "vypadek": AiUnavailableError,
    "timeout": AiTimeoutError,
    # Model odpověděl, takže se tokeny spotřebovaly.
    "odmitnuti": lambda: AiRefusedError(FAKE_USAGE),
    "useknuto": lambda: AiOutputTruncatedError(FAKE_USAGE),
    "neplatne": lambda: AiInvalidOutputError(FAKE_USAGE),
}
_ERROR_MARK = re.compile(rf"\bai-chyba-({'|'.join(FAKE_ERRORS)})\b", re.IGNORECASE)
_FIRST_TIME_MARK = re.compile(r"\bai-chyba-poprve\b", re.IGNORECASE)
# Zadání, která už jednou selhala (platí do restartu serveru).
_failed_once: set[str] = set()
_REACT_DEPENDENCY = re.compile(r'"react"\s*:')

FAKE_RESULTS: dict[str, dict[str, Any]] = {
    "nodejs": {
        "project_type": "nodejs",
        "description": "Ukázkový server v Node.js s REST API postaveným na Expressu.",
        "technologies": ["Node.js", "Express"],
        "services": [
            {
                "name": "api",
                "path": "",
                "image": "node:24-alpine",
                "install_command": "npm ci",
                "build_command": None,
                "start_command": "npm start",
                "port": 3000,
            }
        ],
        "environment": [
            {
                "name": "PORT",
                "example": "3000",
                "description": "Port, na kterém server běží.",
                "is_secret": False,
                "is_required": True,
            }
        ],
        "databases": [],
        "warnings": [],
        "confidence": "high",
    },
    "python": {
        "project_type": "python",
        "description": "Ukázkové REST API v Pythonu postavené na frameworku FastAPI.",
        "technologies": ["Python", "FastAPI", "Uvicorn"],
        "services": [
            {
                "name": "api",
                "path": "",
                "image": "python:3.12-slim",
                "install_command": "pip install -r requirements.txt",
                "build_command": None,
                "start_command": "uvicorn app.main:app --host 0.0.0.0 --port 8000",
                "port": 8000,
            }
        ],
        "environment": [],
        "databases": [],
        "warnings": ["Repozitář neobsahuje testy."],
        "confidence": "high",
    },
    "react": {
        "project_type": "react",
        "description": "Ukázková webová aplikace v Reactu sestavená nástrojem Vite.",
        "technologies": ["React", "Vite"],
        "services": [
            {
                "name": "web",
                "path": "",
                "image": "node:24-alpine",
                "install_command": "npm ci",
                "build_command": None,
                "start_command": "npm run dev -- --host 0.0.0.0",
                "port": 5173,
            }
        ],
        "environment": [],
        "databases": [],
        "warnings": [],
        "confidence": "high",
    },
}


def fake_project_type(prompt: str) -> str:
    if "package.json" not in prompt:
        return "python"
    return "react" if _REACT_DEPENDENCY.search(prompt) else "nodejs"


class FakeClaudeClient:
    """Stejné rozhraní jako ClaudeClient."""

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        return None

    def generate[T: BaseModel](self, *, system: str, prompt: str, schema: type[T]) -> AiResult[T]:
        if error := _ERROR_MARK.search(prompt):
            raise FAKE_ERRORS[error.group(1).lower()]()
        if _FIRST_TIME_MARK.search(prompt) and prompt not in _failed_once:
            _failed_once.add(prompt)
            raise AiOverloadedError()
        # Výsledek projde stejnou kontrolou jako skutečná odpověď. Když se schéma změní a
        # ukázková data ne, testy hned spadnou.
        data = json.dumps(FAKE_RESULTS[fake_project_type(prompt)])
        return AiResult(output=schema.model_validate_json(data), model=FAKE_MODEL, usage=FAKE_USAGE)
