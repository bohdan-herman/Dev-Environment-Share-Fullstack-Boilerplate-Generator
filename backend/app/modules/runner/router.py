"""Modul runner – spuštění projektu na počítači uživatele."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.auth.dependencies import CurrentUser
from app.modules.project_config.service import find_config
from app.modules.projects.service import get_visible_project
from app.modules.runner.package import build_package, package_name

router = APIRouter(prefix="/projects/{project_id}/run-package", tags=["runner"])


@router.get(
    "",
    response_class=Response,
    responses={
        200: {"description": "Archiv ZIP.", "content": {"application/zip": {}}},
        401: {"description": "Uživatel není přihlášen."},
        404: {"description": "Projekt neexistuje nebo není dostupný."},
        409: {"description": "Projekt nemá konfiguraci ke spuštění."},
    },
)
def download_run_package(
    project_id: uuid.UUID, user: CurrentUser, db: Annotated[Session, Depends(get_db)]
) -> Response:
    """Balíček s konfigurací, skripty a návodem. Stáhne ho každý, kdo smí vidět projekt."""
    project = get_visible_project(db, project_id, user)
    content = build_package(project, find_config(db, project.id))
    return Response(
        content,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{package_name(project)}.zip"'},
    )
