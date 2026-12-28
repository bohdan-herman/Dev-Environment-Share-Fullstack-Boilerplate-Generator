"""V jakém stavu je AI konfigurace projektů – pro karty v seznamu."""

import uuid
from collections.abc import Sequence
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.ai.models import ACTIVE_STATUSES, Analysis
from app.modules.project_config.models import ProjectConfig
from app.modules.projects.models import Project

# none = projekt se ještě neanalyzoval, running = analýza čeká nebo běží,
# failed = žádná analýza se zatím nepovedla, not_runnable = je jen popis,
# outdated = konfigurace je pro jiný commit, ready = jde spustit.
AiState = Literal["none", "running", "failed", "not_runnable", "outdated", "ready"]


def is_outdated(project: Project, commit_sha: str | None) -> bool:
    """Patří výsledek analýzy k jinému commitu, než na kterém je projekt teď?"""
    return project.commit_sha is not None and project.commit_sha != commit_sha


def get_ai_states(db: Session, projects: Sequence[Project]) -> dict[uuid.UUID, AiState]:
    """Stavy více projektů dvěma dotazy, bez načítání výsledků a obsahu souborů."""
    ids = [project.id for project in projects]
    last_status = {
        project_id: status
        for project_id, status in db.execute(
            select(Analysis.project_id, Analysis.status)
            .where(Analysis.project_id.in_(ids))
            # Od nejstarší: ve slovníku zůstane stav té poslední.
            .order_by(Analysis.created_at, Analysis.id.desc())
        )
    }
    configs = {
        project_id: (commit_sha, has_files)
        for project_id, commit_sha, has_files in db.execute(
            select(
                ProjectConfig.project_id,
                ProjectConfig.commit_sha,
                func.jsonb_array_length(ProjectConfig.files) > 0,
            ).where(ProjectConfig.project_id.in_(ids))
        )
    }

    def state(project: Project) -> AiState:
        status = last_status.get(project.id)
        if status in ACTIVE_STATUSES:
            return "running"
        # Pozdější neúspěch starší konfiguraci nezneplatní.
        if project.id in configs:
            commit_sha, has_files = configs[project.id]
            if not has_files or commit_sha is None:
                return "not_runnable"
            return "outdated" if is_outdated(project, commit_sha) else "ready"
        return "failed" if status == "failed" else "none"

    return {project.id: state(project) for project in projects}
