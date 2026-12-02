"""Logika modulu projects – přidání, výpis, detail a smazání projektu."""

import uuid
from dataclasses import asdict

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.modules.projects.github_client import GitHubClient
from app.modules.projects.models import Project
from app.modules.projects.repo_reader import read_repository
from app.modules.projects.url_parser import parse_repo_url
from app.modules.users.models import User


def project_exists(project_id: uuid.UUID) -> ConflictError:
    return ConflictError(
        "Tento repozitář už máte přidaný.",
        code="project_exists",
        details={"field": "repo_url", "project_id": str(project_id)},
    )


def project_not_found() -> NotFoundError:
    return NotFoundError("Projekt nebyl nalezen.", code="project_not_found")


def find_by_repo_url(db: Session, owner: User, repo_url: str) -> Project | None:
    return db.scalar(
        select(Project).where(
            Project.owner_id == owner.id, func.lower(Project.repo_url) == repo_url.lower()
        )
    )


def create_project(db: Session, github: GitHubClient, owner: User, repo_url: str) -> Project:
    """Přidá projekt: ověří repozitář na GitHubu, načte strukturu a klíčové soubory a uloží ho.

    Chyby: 409 repozitář už uživatel přidal, 404 repozitář neexistuje nebo není veřejný,
    502/503 GitHub je nedostupný nebo omezil požadavky.
    """
    ref = parse_repo_url(repo_url)

    # Duplicitu zkontrolujeme ještě před voláním GitHubu – šetří to limit požadavků.
    existing = find_by_repo_url(db, owner, ref.url)
    if existing:
        raise project_exists(existing.id)

    metadata = github.get_repository(ref)
    # GitHub vrací správnou velikost písmen a nové jméno u přejmenovaného repozitáře.
    canonical_url = metadata.ref.url
    existing = find_by_repo_url(db, owner, canonical_url)
    if existing:
        raise project_exists(existing.id)

    snapshot = read_repository(github, metadata)
    project = Project(
        owner_id=owner.id,
        repo_url=canonical_url,
        repo_owner=metadata.owner,
        repo_name=metadata.name,
        default_branch=metadata.default_branch,
        description=metadata.description,
        primary_language=metadata.primary_language,
        license_spdx=metadata.license_spdx,
        stars=metadata.stars,
        **asdict(snapshot),
    )
    db.add(project)
    try:
        db.commit()
    except IntegrityError as exc:
        # Souběžné přidání stejného repozitáře – předběhl nás jiný požadavek.
        db.rollback()
        existing = find_by_repo_url(db, owner, canonical_url)
        raise project_exists(existing.id if existing else uuid.uuid4()) from exc
    db.refresh(project)
    return project


def list_user_projects(db: Session, owner: User) -> list[Project]:
    """Projekty uživatele, nejnovější první."""
    return list(
        db.scalars(
            select(Project)
            .where(Project.owner_id == owner.id)
            .order_by(Project.created_at.desc(), Project.id)
        )
    )


def get_visible_project(db: Session, project_id: uuid.UUID, user: User) -> Project:
    """Projekt, který uživatel smí vidět: vlastní, nebo zveřejněný.

    Cizí rozpracovaný projekt se tváří jako neexistující (404), aby nešlo zjistit, že existuje.
    """
    project = db.get(Project, project_id)
    if project is None or (project.owner_id != user.id and project.status != "published"):
        raise project_not_found()
    return project


def delete_project(db: Session, project_id: uuid.UUID, user: User) -> None:
    """Smaže projekt. Smí jen jeho autor (cizí zveřejněný projekt → 403)."""
    project = get_visible_project(db, project_id, user)
    if project.owner_id != user.id:
        raise ForbiddenError("Smazat projekt může jen jeho autor.", code="not_project_owner")
    db.delete(project)
    db.commit()
