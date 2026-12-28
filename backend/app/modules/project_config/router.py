"""Modul project_config – popis a soubory ke spuštění projektu a jejich ruční úprava."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.ai.service import get_last_result
from app.modules.auth.dependencies import CurrentUser
from app.modules.project_config import service
from app.modules.project_config.schemas import ConfigOut, ConfigUpdate
from app.modules.projects.models import Project
from app.modules.projects.service import get_own_project, get_visible_project

Db = Annotated[Session, Depends(get_db)]


def get_edited_project(project_id: uuid.UUID, user: CurrentUser, db: Db) -> Project:
    return get_own_project(db, project_id, user, "Upravit konfiguraci")


OwnProject = Annotated[Project, Depends(get_edited_project)]

READ_RESPONSES: dict[int | str, dict] = {
    401: {"description": "Uživatel není přihlášen."},
    404: {"description": "Projekt neexistuje, není dostupný nebo ještě nemá konfiguraci."},
}
WRITE_RESPONSES: dict[int | str, dict] = {
    **READ_RESPONSES,
    403: {"description": "Projekt patří jinému uživateli."},
}

router = APIRouter(prefix="/projects/{project_id}/config", tags=["config"])


@router.get("", responses=READ_RESPONSES)
def get_config(project_id: uuid.UUID, user: CurrentUser, db: Db) -> ConfigOut:
    """Aktuální konfigurace. Vidí ji každý, kdo smí vidět projekt."""
    project = get_visible_project(db, project_id, user)
    return ConfigOut.model_validate(service.get_config(db, project.id))


@router.put(
    "",
    responses={
        **WRITE_RESPONSES,
        409: {"description": "Konfigurace se mezitím změnila."},
        422: {"description": "Neplatná data nebo konfigurace neprošla bezpečnostní kontrolou."},
    },
)
def update_config(data: ConfigUpdate, project: OwnProject, db: Db) -> ConfigOut:
    """Uloží ruční úpravu popisu a souborů. Výsledek AI se nemění."""
    return ConfigOut.model_validate(service.update_config(db, project, data))


@router.post("/restore", responses=WRITE_RESPONSES)
def restore_config(project: OwnProject, db: Db) -> ConfigOut:
    """Zahodí ruční úpravy a vrátí verzi z poslední úspěšné analýzy."""
    # Bez zámku by starší výsledek mohl přepsat analýzu, která právě skončila.
    service.lock_config(db, project.id)
    analysis = get_last_result(db, project.id)
    if analysis is None or analysis.result is None:
        raise service.ConfigNotFoundError()
    service.store_ai_version(
        db, project.id, analysis.id, analysis.commit_sha, analysis.result, keep_edits=False
    )
    db.commit()
    db.expire_all()
    return ConfigOut.model_validate(service.get_config(db, project.id))
