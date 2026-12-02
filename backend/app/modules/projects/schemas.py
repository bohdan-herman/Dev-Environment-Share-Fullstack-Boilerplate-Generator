"""Schémata modulu projects (vstupy a odpovědi API)."""

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, computed_field

from app.modules.projects.url_parser import parse_repo_url


def _canonical_repo_url(value: str) -> str:
    # InvalidRepoUrlError je ValueError → Pydantic vrátí 422 s českou zprávou parseru.
    return parse_repo_url(value).url


class ProjectCreate(BaseModel):
    """Přidání projektu odkazem na veřejný repozitář."""

    repo_url: Annotated[
        str,
        Field(max_length=500, description="Odkaz na veřejný repozitář na GitHubu."),
        AfterValidator(_canonical_repo_url),
    ]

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
    """Detail projektu včetně struktury a seznamu klíčových souborů."""

    default_branch: str
    file_tree: list[TreeItem]
    key_files: list[KeyFileInfo]
    tree_truncated: bool

    @classmethod
    def from_project(cls, project: Any) -> "ProjectDetail":
        return cls.model_validate(project)
