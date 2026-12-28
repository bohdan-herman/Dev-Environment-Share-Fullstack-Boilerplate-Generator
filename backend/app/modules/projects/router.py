"""Modul projects – projekty přidané odkazem na repozitář."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.ai.schemas import AiSummary, NewerAnalysis
from app.modules.ai.service import fail_interrupted, get_last_result
from app.modules.auth.dependencies import CurrentUser
from app.modules.github_account.dependencies import UserGitHub
from app.modules.github_account.service import has_github_token
from app.modules.project_config.service import find_config
from app.modules.projects import service
from app.modules.projects.ai_state import get_ai_states, is_outdated
from app.modules.projects.models import Project
from app.modules.projects.schemas import (
    BranchOut,
    MyProject,
    ProjectCreate,
    ProjectDetail,
    ProjectQuotaOut,
    ProjectSync,
    ProjectSyncResult,
)
from app.modules.users.models import User

router = APIRouter(prefix="/projects", tags=["projects"])

Db = Annotated[Session, Depends(get_db)]
# Požadavky na GitHub jdou za uživatele: s připojeným GitHubem z jeho limitu.
GitHub = UserGitHub

AUTH_RESPONSES: dict[int | str, dict] = {401: {"description": "Uživatel není přihlášen."}}


def detail(db: Session, project: Project, user: User) -> ProjectDetail:
    """Detail projektu s popisem od AI; s připojeným GitHubem autora se kontroluje častěji."""
    result = ProjectDetail.from_project(project, fast_sync=has_github_token(db, project.owner_id))
    config = find_config(db, project.id)
    last = get_last_result(db, project.id)
    # S ruční úpravou platí dál verze, kterou autor upravil, i když je nějaká analýza novější.
    if config and config.analysis:
        summary = AiSummary.from_analysis(config.analysis, config.description)
        if last and last.id != config.analysis_id and user.id == project.owner_id:
            summary.newer_analysis = NewerAnalysis(
                commit_sha=last.commit_sha,
                created_at=last.finished_at,
                is_outdated=is_outdated(project, last.commit_sha),
            )
    elif last:
        summary = AiSummary.from_analysis(last)
    else:
        return result
    summary.is_outdated = is_outdated(project, summary.commit_sha)
    result.ai_summary = summary
    return result


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    responses={
        **AUTH_RESPONSES,
        403: {"description": "Uživatel má maximální počet projektů."},
        404: {"description": "Repozitář nebo větev neexistuje (nebo není veřejný)."},
        409: {"description": "Repozitář už uživatel přidal."},
        422: {"description": "Neplatný odkaz na repozitář."},
        502: {"description": "GitHub je nedostupný."},
        503: {"description": "GitHub omezil počet požadavků."},
    },
)
def create_project(data: ProjectCreate, user: CurrentUser, db: Db, github: GitHub) -> ProjectDetail:
    """Přidá projekt odkazem na veřejný repozitář na GitHubu.

    Server načte metadata repozitáře, poslední commit sledované větve (výchozí, pokud není
    zadaná), strukturu a klíčové soubory v tomto commitu. Projekt se uloží jako
    rozpracovaný (draft).
    """
    project = service.create_project(db, github, user, data.repo_url, data.branch)
    return detail(db, project, user)


@router.get("/mine", responses=AUTH_RESPONSES)
def list_my_projects(user: CurrentUser, db: Db) -> list[MyProject]:
    """Projekty přihlášeného uživatele se stavem AI analýzy, nejnovější první."""
    projects = service.list_user_projects(db, user)
    states = get_ai_states(db, projects)
    running = [project.id for project in projects if states[project.id] == "running"]
    # Spadlá analýza by jinak na kartě běžela donekonečna.
    if sum(fail_interrupted(db, project_id) for project_id in running):
        states = get_ai_states(db, projects)
    return [MyProject.from_project(project, states[project.id]) for project in projects]


@router.get("/quota", responses=AUTH_RESPONSES)
def get_quota(user: CurrentUser, db: Db) -> ProjectQuotaOut:
    """Kolik projektů má přihlášený uživatel a kolik jich smí mít."""
    return ProjectQuotaOut.model_validate(service.get_quota(db, user))


@router.get(
    "/{project_id}",
    responses={**AUTH_RESPONSES, 404: {"description": "Projekt neexistuje nebo není dostupný."}},
)
def get_project(project_id: uuid.UUID, user: CurrentUser, db: Db) -> ProjectDetail:
    """Detail projektu – vlastního, nebo zveřejněného."""
    return detail(db, service.get_visible_project(db, project_id, user), user)


GITHUB_RESPONSES: dict[int | str, dict] = {
    502: {"description": "GitHub je nedostupný."},
    503: {"description": "GitHub omezil počet požadavků."},
}


@router.get(
    "/{project_id}/branches",
    responses={
        **AUTH_RESPONSES,
        404: {"description": "Projekt neexistuje nebo není dostupný."},
        **GITHUB_RESPONSES,
    },
)
def list_branches(
    project_id: uuid.UUID, user: CurrentUser, db: Db, github: GitHub
) -> list[BranchOut]:
    """Větve repozitáře projektu (výchozí první). Čte se přímo z GitHubu."""
    branches = service.list_branches(db, github, project_id, user)
    return [BranchOut.model_validate(branch) for branch in branches]


@router.post(
    "/{project_id}/sync",
    responses={
        **AUTH_RESPONSES,
        403: {"description": "Projekt patří jinému uživateli."},
        404: {"description": "Projekt, repozitář nebo větev neexistuje."},
        **GITHUB_RESPONSES,
    },
)
def sync_project(
    project_id: uuid.UUID,
    user: CurrentUser,
    db: Db,
    github: GitHub,
    data: ProjectSync | None = None,
) -> ProjectSyncResult:
    """Aktualizuje projekt z GitHubu na poslední commit sledované větve.

    S `branch` přepne sledovanou větev. Strukturu a klíčové soubory načte znovu, jen když
    se commit změnil. Smí jen autor projektu.
    """
    branch = data.branch if data else None
    project, changed = service.sync_project(db, github, project_id, user, branch)
    return ProjectSyncResult(project=detail(db, project, user), changed=changed)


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
