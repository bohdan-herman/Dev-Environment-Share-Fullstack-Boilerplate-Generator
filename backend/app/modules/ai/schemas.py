"""Odpovědi API modulu ai. Tvar výsledku od Claude je v result.py."""

import uuid
from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict

from app.modules.ai.models import Analysis
from app.modules.ai.result import AnalysisResult, ProjectType


class ConfigFileOut(BaseModel):
    path: str
    content: str


class StoredResult(AnalysisResult):
    """Uložený výsledek analýzy."""

    # Co se do vstupu pro AI nedostalo celé a kolik hodnot se skrylo.
    input_notes: list[str] = []
    # Soubory ke spuštění složené ze šablon. Prázdné, když projekt spustit nejde.
    files: list[ConfigFileOut] = []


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


class AiSummary(BaseModel):
    """Popis projektu od AI s úpravami autora. Vidí ho každý, kdo smí vidět projekt."""

    project_type: ProjectType
    description: str
    technologies: list[str]
    # Commit, ze kterého popis vznikl (projekt mezitím mohl přejít na novější).
    commit_sha: str | None
    created_at: datetime

    @classmethod
    def from_analysis(cls, analysis: Analysis, description: str | None = None) -> Self:
        """`description` je aktuální popis, který mohl autor projektu upravit."""
        data = (analysis.result or {}) | {
            "commit_sha": analysis.commit_sha,
            "created_at": analysis.finished_at,
        }
        return cls.model_validate(data | ({"description": description} if description else {}))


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
