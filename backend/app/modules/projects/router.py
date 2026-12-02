"""Modul projects – projekty přidané odkazem na repozitář."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.auth.dependencies import CurrentUser
from app.modules.projects import service
from app.modules.projects.github_client import GitHubClient, get_github_client
from app.modules.projects.schemas import ProjectCreate, ProjectDetail, ProjectSummary

router = APIRouter(prefix="/projects", tags=["projects"])

Db = Annotated[Session, Depends(get_db)]
GitHub = Annotated[GitHubClient, Depends(get_github_client)]

AUTH_RESPONSES: dict[int | str, dict] = {401: {"description": "Uživatel není přihlášen."}}


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    responses={
        **AUTH_RESPONSES,
        404: {"description": "Repozitář neexistuje nebo není veřejný."},
        409: {"description": "Repozitář už uživatel přidal."},
        422: {"description": "Neplatný odkaz na repozitář."},
        502: {"description": "GitHub je nedostupný."},
        503: {"description": "GitHub omezil počet požadavků."},
    },
)
def create_project(data: ProjectCreate, user: CurrentUser, db: Db, github: GitHub) -> ProjectDetail:
    """Přidá projekt odkazem na veřejný repozitář na GitHubu.

    Server načte metadata repozitáře, jeho strukturu a klíčové soubory. Projekt se uloží
    jako rozpracovaný (draft).
    """
    project = service.create_project(db, github, user, data.repo_url)
    return ProjectDetail.from_project(project)


@router.get("/mine", responses=AUTH_RESPONSES)
def list_my_projects(user: CurrentUser, db: Db) -> list[ProjectSummary]:
    """Projekty přihlášeného uživatele, nejnovější první."""
    return [ProjectSummary.model_validate(p) for p in service.list_user_projects(db, user)]


@router.get(
    "/{project_id}",
    responses={**AUTH_RESPONSES, 404: {"description": "Projekt neexistuje nebo není dostupný."}},
)
def get_project(project_id: uuid.UUID, user: CurrentUser, db: Db) -> ProjectDetail:
    """Detail projektu – vlastního, nebo zveřejněného."""
    return ProjectDetail.from_project(service.get_visible_project(db, project_id, user))


@router.delete(
    "/{project_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        **AUTH_RESPONSES,
        403: {"description": "Projekt patří jinému uživateli."},
        404: {"description": "Projekt neexistuje."},
    },
)
def delete_project(project_id: uuid.UUID, user: CurrentUser, db: Db) -> None:
    """Smaže projekt. Smí jen jeho autor."""
    service.delete_project(db, project_id, user)
