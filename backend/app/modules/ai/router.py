"""Modul ai – spuštění AI analýzy projektu, její stav a výsledek."""

import uuid
from functools import lru_cache
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal, engine, get_db
from app.modules.ai import service
from app.modules.ai.schemas import AiStatus, AnalysisDetail, AnalysisQuotaOut, AnalysisSummary
from app.modules.ai.service import AnalysisRunner
from app.modules.auth.dependencies import CurrentUser
from app.modules.projects.models import Project
from app.modules.projects.service import get_own_project


@lru_cache
def get_analysis_runner() -> AnalysisRunner:
    """Jeden správce analýz na celý proces."""
    return AnalysisRunner(engine, SessionLocal)


Db = Annotated[Session, Depends(get_db)]
Runner = Annotated[AnalysisRunner, Depends(get_analysis_runner)]


def get_analysed_project(project_id: uuid.UUID, user: CurrentUser, db: Db) -> Project:
    """Analýzy projektu vidí a spouští jen jeho autor."""
    return get_own_project(db, project_id, user, "Analyzovat projekt")


OwnProject = Annotated[Project, Depends(get_analysed_project)]

AUTH_RESPONSES: dict[int | str, dict] = {401: {"description": "Uživatel není přihlášen."}}
PROJECT_RESPONSES: dict[int | str, dict] = {
    **AUTH_RESPONSES,
    403: {"description": "Projekt patří jinému uživateli."},
    404: {"description": "Projekt nebo analýza neexistuje."},
}

router = APIRouter(prefix="/ai", tags=["ai"])
analyses_router = APIRouter(prefix="/projects/{project_id}/analyses", tags=["ai"])


@router.get("/status", responses=AUTH_RESPONSES)
def get_status(user: CurrentUser, db: Db) -> AiStatus:
    """Je AI analýza na serveru zapnutá a kolik analýz uživateli tento měsíc zbývá."""
    return AiStatus(
        available=get_settings().ai_available,
        quota=AnalysisQuotaOut.model_validate(service.get_quota(db, user.id)),
    )


@analyses_router.post(
    "",
    status_code=status.HTTP_202_ACCEPTED,
    responses={
        **PROJECT_RESPONSES,
        409: {"description": "Analýza projektu už probíhá."},
        422: {"description": "Repozitář je prázdný."},
        429: {"description": "Uživatel vyčerpal měsíční limit analýz."},
        503: {"description": "AI analýza není na serveru zapnutá."},
    },
)
def start_analysis(project: OwnProject, db: Db, runner: Runner) -> AnalysisDetail:
    """Spustí analýzu na pozadí a hned vrátí její id. Stav se zjišťuje opakovaným dotazem."""
    return AnalysisDetail.model_validate(runner.start(db, project, project.owner_id))


@analyses_router.get("", responses=PROJECT_RESPONSES)
def list_analyses(project: OwnProject, db: Db) -> list[AnalysisSummary]:
    """Poslední analýzy projektu bez výsledků, nejnovější první."""
    service.fail_interrupted(db, project.id)
    return [AnalysisSummary.model_validate(item) for item in service.list_analyses(db, project.id)]


@analyses_router.get("/{analysis_id}", responses=PROJECT_RESPONSES)
def get_analysis(project: OwnProject, analysis_id: uuid.UUID, db: Db) -> AnalysisDetail:
    """Stav jedné analýzy, po dokončení i s výsledkem."""
    # Spadlou analýzu by jinak stránka sledovala donekonečna.
    service.fail_interrupted(db, project.id)
    return AnalysisDetail.model_validate(service.get_analysis(db, project.id, analysis_id))
