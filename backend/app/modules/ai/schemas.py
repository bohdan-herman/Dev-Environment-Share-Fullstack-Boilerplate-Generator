"""Schéma výsledku AI analýzy – v tomto tvaru odpovídá Claude."""

from pydantic import BaseModel, Field


class AnalysisResult(BaseModel):
    """Zatím jen popis projektu, údaje pro konfiguraci přibudou v dalších etapách."""

    description: str = Field(min_length=1, max_length=5000)
