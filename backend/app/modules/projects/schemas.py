"""Schémata modulu projects (vstupy a odpovědi API)."""

import uuid
from datetime import datetime, timedelta
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, computed_field

from app.core.config import get_settings
from app.modules.ai.schemas import AiSummary
from app.modules.projects.ai_state import AiState
from app.modules.projects.url_parser import parse_repo_url


def _canonical_repo_url(value: str) -> str:
    # InvalidRepoUrlError je ValueError → Pydantic vrátí 422 s českou zprávou parseru.
    return parse_repo_url(value).url


def _branch_name(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    if not value:
        raise ValueError("Zadejte název větve.")
    return value


BranchName = Annotated[
    str | None,
    Field(default=None, max_length=255, description="Název větve (výchozí: výchozí větev)."),
    AfterValidator(_branch_name),
]


class ProjectCreate(BaseModel):
    """Přidání projektu odkazem na veřejný repozitář."""

    repo_url: Annotated[
        str,
        Field(max_length=500, description="Odkaz na veřejný repozitář na GitHubu."),
        AfterValidator(_canonical_repo_url),
    ]
    branch: BranchName = None

    model_config = {
        "json_schema_extra": {"examples": [{"repo_url": "https://github.com/fastapi/fastapi"}]}
    }


class ProjectSummary(BaseModel):
    """Projekt v seznamu."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner_id: uuid.UUID
    repo_url: str
    repo_owner: str
    repo_name: str
    description: str | None
    primary_language: str | None
    license_spdx: str | None
    stars: int
    status: Literal["draft", "published"]
    created_at: datetime
    updated_at: datetime

    @computed_field  # type: ignore[prop-decorator]
    @property
    def full_name(self) -> str:
        return f"{self.repo_owner}/{self.repo_name}"


class MyProject(ProjectSummary):
    """Vlastní projekt v seznamu."""

    ai_state: AiState = "none"

    @classmethod
    def from_project(cls, project: Any, ai_state: AiState) -> "MyProject":
        summary = cls.model_validate(project)
        summary.ai_state = ai_state
        return summary


class KeyFileInfo(BaseModel):
    """Klíčový soubor bez obsahu – obsah zpracuje AI na serveru (výstup 2)."""

    path: str
    size: int
    truncated: bool = False
    skipped: str | None = None


class TreeItem(BaseModel):
    path: str
    type: Literal["file", "dir"]
    size: int | None = None


class ProjectDetail(ProjectSummary):
    """Detail projektu včetně sledované verze kódu, struktury a klíčových souborů."""

    default_branch: str
    branch: str
    commit_sha: str | None
    commit_message: str | None
    commit_author: str | None
    commit_date: datetime | None
    synced_at: datetime
    # Proč selhala poslední automatická aktualizace (None = v pořádku).
    sync_error: str | None
    file_tree: list[TreeItem]
    key_files: list[KeyFileInfo]
    tree_truncated: bool
    # Popis a technologie z poslední úspěšné analýzy (None = projekt ještě nemá žádnou).
    ai_summary: AiSummary | None = None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def commit_url(self) -> str | None:
        """Odkaz na commit na GitHubu."""
        return f"{self.repo_url}/commit/{self.commit_sha}" if self.commit_sha else None

    # Autor má připojený GitHub – projekt se kontroluje častěji (do odpovědi se nepíše).
    fast_sync: bool = Field(default=False, exclude=True)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def next_sync_at(self) -> datetime | None:
        """Kdy nejdřív proběhne automatická aktualizace (None = plánovač je vypnutý)."""
        settings = get_settings()
        if not settings.auto_sync_active:
            return None
        minutes = (
            settings.auto_sync_connected_interval_minutes
            if self.fast_sync
            else settings.auto_sync_interval_minutes
        )
        return self.synced_at + timedelta(minutes=minutes)

    @classmethod
    def from_project(cls, project: Any, *, fast_sync: bool = False) -> "ProjectDetail":
        detail = cls.model_validate(project)
        detail.fast_sync = fast_sync
        return detail


class BranchOut(BaseModel):
    """Větev repozitáře."""

    model_config = ConfigDict(from_attributes=True)

    name: str
    sha: str
    is_default: bool
    # Tuto větev projekt právě sleduje.
    is_current: bool


class ProjectSync(BaseModel):
    """Aktualizace projektu z GitHubu, případně se změnou sledované větve."""

    branch: BranchName = None


class ProjectSyncResult(BaseModel):
    project: ProjectDetail
    # Načetl se novější commit nebo jiná větev (jinak byl projekt aktuální).
    changed: bool


class ProjectQuotaOut(BaseModel):
    """Kolik projektů uživatel má a kolik smí mít."""

    model_config = ConfigDict(from_attributes=True)

    used: int
    limit: int
    remaining: int
