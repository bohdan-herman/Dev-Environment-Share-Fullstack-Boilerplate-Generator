"""Schémata konfigurace projektu (vstupy a odpovědi API)."""

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    computed_field,
)

from app.modules.ai.result import MAX_DESCRIPTION, remove_invisible
from app.modules.runner.package import app_ports, can_run


def _clean_description(value: str) -> str:
    value = remove_invisible(value.replace("\r\n", "\n")).strip()
    if not value:
        raise ValueError("Popis nesmí být prázdný.")
    return value


def _unix_lines(value: str) -> str:
    return value.replace("\r\n", "\n")


class ConfigFileData(BaseModel):
    path: Annotated[str, Field(max_length=100)]
    # Délku a obsah hlídá bezpečnostní kontrola, která umí říct, co a kde je špatně.
    content: Annotated[str, AfterValidator(_unix_lines)]


class AppAddress(BaseModel):
    """Adresa části projektu po spuštění na počítači uživatele."""

    service: str
    url: str


class ConfigOut(BaseModel):
    """Aktuální popis a soubory ke spuštění projektu."""

    model_config = ConfigDict(from_attributes=True)

    description: str
    files: list[ConfigFileData]
    is_edited: bool
    analysis_id: uuid.UUID | None
    commit_sha: str | None
    updated_at: datetime

    @computed_field  # type: ignore[prop-decorator]
    @property
    def can_run(self) -> bool:
        """Jde stáhnout balíček pro lokální spuštění?"""
        return can_run(self.files, self.commit_sha)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def addresses(self) -> list[AppAddress]:
        files = [item.model_dump() for item in self.files]
        return [AppAddress(service=port.service, url=port.url) for port in app_ports(files)]


class ConfigUpdate(BaseModel):
    """Ruční úprava. Posílá se celý popis a všechny soubory."""

    description: Annotated[
        str, Field(max_length=MAX_DESCRIPTION), AfterValidator(_clean_description)
    ]
    files: list[ConfigFileData]
    # Hodnota z verze, kterou autor upravoval. Novější změnu tak nejde omylem přepsat.
    updated_at: AwareDatetime
