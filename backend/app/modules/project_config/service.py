"""Uložení, úprava a obnovení konfigurace projektu."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError
from app.modules.ai.checks import repo_folders
from app.modules.ai.security import (
    ConfigFile,
    build_folders,
    docker_project_name,
    require_safe_config,
)
from app.modules.project_config.models import ProjectConfig
from app.modules.project_config.schemas import ConfigUpdate
from app.modules.projects.models import Project


class ConfigNotFoundError(NotFoundError):
    code = "config_not_found"
    message = "Projekt ještě nemá konfiguraci. Nejdřív spusťte AI analýzu."


class ConfigChangedError(ConflictError):
    code = "config_changed"
    message = "Konfigurace se mezitím změnila. Načtěte ji prosím znovu."


def find_config(db: Session, project_id: uuid.UUID) -> ProjectConfig | None:
    return db.scalar(select(ProjectConfig).where(ProjectConfig.project_id == project_id))


def get_config(db: Session, project_id: uuid.UUID) -> ProjectConfig:
    config = find_config(db, project_id)
    if config is None:
        raise ConfigNotFoundError()
    return config


def lock_config(db: Session, project_id: uuid.UUID) -> None:
    """Do konce transakce konfiguraci nikdo jiný nezmění."""
    db.execute(
        select(ProjectConfig.id).where(ProjectConfig.project_id == project_id).with_for_update()
    )


def store_ai_version(
    db: Session,
    project_id: uuid.UUID,
    analysis_id: uuid.UUID,
    commit_sha: str | None,
    result: dict[str, Any],
    *,
    keep_edits: bool,
) -> None:
    """Nastaví konfiguraci podle výsledku analýzy. Transakci potvrdí volající.

    S `keep_edits` zůstane ručně upravená konfigurace beze změny. Rozhodne o tom databáze
    v jednom příkazu, takže se neztratí ani úprava uložená ve stejnou chvíli.
    """
    values = {
        "analysis_id": analysis_id,
        "commit_sha": commit_sha,
        "description": result["description"],
        "files": result.get("files", []),
        "is_edited": False,
        "updated_at": datetime.now(UTC),
    }
    db.execute(
        insert(ProjectConfig)
        .values(id=uuid.uuid4(), project_id=project_id, **values)
        .on_conflict_do_update(
            index_elements=[ProjectConfig.project_id],
            set_=values,
            where=ProjectConfig.is_edited.is_(False) if keep_edits else None,
        )
    )


def update_config(db: Session, project: Project, data: ConfigUpdate) -> ProjectConfig:
    """Uloží ruční úpravu autora.

    Chyby: 404 projekt konfiguraci nemá, 409 mezitím se změnila, 422 neprošla kontrolou.
    """
    config = db.scalar(
        select(ProjectConfig)
        .where(ProjectConfig.project_id == project.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if config is None:
        raise ConfigNotFoundError()
    if config.updated_at != data.updated_at:
        raise ConfigChangedError()

    ai_version = (config.analysis.result if config.analysis else None) or {}
    # Popis jde upravit i u projektu, který spustit neumíme a soubory nemá.
    if data.files:
        folders = repo_folders(project)
        if project.commit_sha != config.commit_sha:
            # Struktura projektu je už z jiného commitu. Ověřené jsou jen složky, které
            # konfigurace používá od začátku.
            folders = build_folders([*config.files, *ai_version.get("files", [])])
        require_safe_config(
            [ConfigFile(item.path, item.content) for item in data.files],
            folders,
            docker_project_name(project.repo_owner, project.repo_name),
        )

    config.description = data.description
    config.files = [item.model_dump() for item in data.files]
    # Uložení beze změny nebo ruční návrat k původnímu textu úprava není.
    config.is_edited = (config.description, config.files) != (
        ai_version.get("description"),
        ai_version.get("files", []),
    )
    config.updated_at = datetime.now(UTC)
    db.commit()
    db.refresh(config)
    return config
