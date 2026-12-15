"""Schémata modulu ai: výsledek, ve kterém odpovídá Claude, a odpovědi API."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class AnalysisResult(BaseModel):
    """Zatím jen popis projektu, údaje pro konfiguraci přibudou v dalších etapách."""

    description: str = Field(min_length=1, max_length=5000)


# --- Odpovědi API -------------------------------------------------------------------------


class StoredResult(AnalysisResult):
    """Uložený výsledek analýzy."""

    # Co se do vstupu pro AI nedostalo celé a kolik hodnot se skrylo.
    input_notes: list[str] = []


class AnalysisError(BaseModel):
    """Důvod neúspěchu ve stejném tvaru, jako mají chyby API."""

    model_config = ConfigDict(from_attributes=True)

    code: str
    message: str


class AnalysisSummary(BaseModel):
    """Analýza v historii projektu."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: Literal["pending", "running", "succeeded", "failed"]
    commit_sha: str | None
    model: str
    error: AnalysisError | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class AnalysisDetail(AnalysisSummary):
    result: StoredResult | None


class AnalysisQuotaOut(BaseModel):
    """Kolik analýz uživatel tento měsíc spustil a kolik smí."""

    model_config = ConfigDict(from_attributes=True)

    used: int
    limit: int
    remaining: int
    # Začátek dalšího měsíce, kdy se limit obnoví.
    resets_at: datetime


class AiStatus(BaseModel):
    available: bool
    quota: AnalysisQuotaOut
