"""Logika modulu projects – přidání, výpis, detail, aktualizace a smazání projektu."""

import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.modules.projects.github_client import BranchInfo, CommitInfo, GitHubClient, RepoMetadata
from app.modules.projects.models import Project
from app.modules.projects.repo_reader import RepoSnapshot, read_repository
from app.modules.projects.url_parser import RepoRef, parse_repo_url
from app.modules.users.models import User


def project_exists(project_id: uuid.UUID) -> ConflictError:
    return ConflictError(
        "Tento repozitář už máte přidaný.",
        code="project_exists",
        details={"field": "repo_url", "project_id": str(project_id)},
    )


def project_not_found() -> NotFoundError:
    return NotFoundError("Projekt nebyl nalezen.", code="project_not_found")


def project_limit_reached(limit: int) -> ForbiddenError:
    return ForbiddenError(
        f"Můžete mít nejvýše {limit} projektů. Smažte některý, chcete-li přidat další.",
        code="project_limit_reached",
        details={"limit": limit},
    )


@dataclass(frozen=True)
class ProjectQuota:
    """Kolik projektů uživatel má a kolik smí mít."""

    used: int
    limit: int

    @property
    def remaining(self) -> int:
        return max(self.limit - self.used, 0)


def count_user_projects(db: Session, owner: User) -> int:
    return db.scalar(select(func.count()).where(Project.owner_id == owner.id)) or 0


def get_quota(db: Session, owner: User) -> ProjectQuota:
    return ProjectQuota(
        used=count_user_projects(db, owner), limit=get_settings().max_projects_per_user
    )


def check_project_limit(db: Session, owner: User) -> None:
    """Uživatel může přidat další projekt? (Jinak 403 project_limit_reached.)

    Zamkne řádek uživatele do konce transakce – souběžná přidání téhož uživatele se
    seřadí za sebe a limit nepřekročí.
    """
    db.execute(select(User.id).where(User.id == owner.id).with_for_update())
    limit = get_settings().max_projects_per_user
    if count_user_projects(db, owner) >= limit:
        raise project_limit_reached(limit)


def not_project_owner(action: str) -> ForbiddenError:
    return ForbiddenError(f"{action} může jen jeho autor.", code="not_project_owner")


def find_by_repo_url(db: Session, owner: User, repo_url: str) -> Project | None:
    return db.scalar(
        select(Project).where(
            Project.owner_id == owner.id, func.lower(Project.repo_url) == repo_url.lower()
        )
    )


def _read_version(
    github: GitHubClient, metadata: RepoMetadata, branch: str
) -> tuple[CommitInfo | None, RepoSnapshot]:
    """Poslední commit větve a struktura repozitáře přesně v tomto commitu."""
    commit = github.get_commit(metadata.ref, branch)
    if commit is None:
        # Prázdný repozitář – nemá commit ani soubory.
        return None, RepoSnapshot()
    return commit, read_repository(github, metadata, commit.sha)


def _apply_metadata(project: Project, metadata: RepoMetadata) -> None:
    """Aktuální údaje o repozitáři (popis, jazyk, licence, hvězdy, výchozí větev)."""
    project.default_branch = metadata.default_branch
    project.description = metadata.description
    project.primary_language = metadata.primary_language
    project.license_spdx = metadata.license_spdx
    project.stars = metadata.stars


def _apply_version(
    project: Project, branch: str, commit: CommitInfo | None, snapshot: RepoSnapshot | None
) -> None:
    """Uloží sledovanou větev a commit; snapshot None = struktura se nezměnila."""
    project.branch = branch
    project.commit_sha = commit.sha if commit else None
    project.commit_message = commit.message if commit else None
    project.commit_author = commit.author if commit else None
    project.commit_date = commit.date if commit else None
    project.synced_at = datetime.now(UTC)
    if snapshot is not None:
        for name, value in asdict(snapshot).items():
            setattr(project, name, value)


def create_project(
    db: Session, github: GitHubClient, owner: User, repo_url: str, branch: str | None = None
) -> Project:
    """Přidá projekt: ověří repozitář na GitHubu, načte strukturu a klíčové soubory a uloží ho.

    Sleduje zadanou větev, jinak výchozí větev repozitáře; uloží i její poslední commit.

    Chyby: 409 repozitář už uživatel přidal, 403 uživatel má maximum projektů,
    404 repozitář nebo větev neexistuje, 502/503 GitHub je nedostupný nebo omezil požadavky.
    """
    ref = parse_repo_url(repo_url)

    # Duplicitu a limit zkontrolujeme ještě před voláním GitHubu – šetří to limit požadavků.
    existing = find_by_repo_url(db, owner, ref.url)
    if existing:
        raise project_exists(existing.id)
    check_project_limit(db, owner)

    metadata = github.get_repository(ref)
    # GitHub vrací správnou velikost písmen a nové jméno u přejmenovaného repozitáře.
    canonical_url = metadata.ref.url
    existing = find_by_repo_url(db, owner, canonical_url)
    if existing:
        raise project_exists(existing.id)

    project = Project(
        owner_id=owner.id,
        repo_url=canonical_url,
        repo_owner=metadata.owner,
        repo_name=metadata.name,
    )
    _apply_metadata(project, metadata)
    tracked = branch or metadata.default_branch
    commit, snapshot = _read_version(github, metadata, tracked)
    _apply_version(project, tracked, commit, snapshot)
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


def get_own_project(db: Session, project_id: uuid.UUID, user: User, action: str) -> Project:
    """Projekt, který smí uživatel měnit – jen vlastní (cizí zveřejněný → 403)."""
    project = get_visible_project(db, project_id, user)
    if project.owner_id != user.id:
        raise not_project_owner(action)
    return project


def delete_project(db: Session, project_id: uuid.UUID, user: User) -> None:
    """Smaže projekt. Smí jen jeho autor (cizí zveřejněný projekt → 403)."""
    project = get_own_project(db, project_id, user, "Smazat projekt")
    db.delete(project)
    db.commit()


def _repo_ref(project: Project) -> RepoRef:
    return RepoRef(owner=project.repo_owner, name=project.repo_name)


@dataclass(frozen=True)
class BranchState:
    """Větev repozitáře pro výběr v aplikaci."""

    name: str
    sha: str
    is_default: bool
    is_current: bool


def list_branches(
    db: Session, github: GitHubClient, project_id: uuid.UUID, user: User
) -> list[BranchState]:
    """Větve repozitáře projektu – výchozí první, pak podle názvu."""
    project = get_visible_project(db, project_id, user)
    branches: list[BranchInfo] = github.get_branches(_repo_ref(project))
    states = [
        BranchState(
            name=branch.name,
            sha=branch.sha,
            is_default=branch.name == project.default_branch,
            is_current=branch.name == project.branch,
        )
        for branch in branches
    ]
    return sorted(states, key=lambda state: not state.is_default)


def refresh_project(
    db: Session, github: GitHubClient, project: Project, branch: str | None = None
) -> bool:
    """Znovu načte projekt z GitHubu (bez kontroly oprávnění), případně přepne větev.

    Strukturu a klíčové soubory načte jen tehdy, když se commit změnil – šetří to limit
    požadavků na GitHub. Vrátí, zda se verze kódu změnila. Úspěch smaže uloženou chybu
    automatické aktualizace.
    """
    metadata = github.get_repository(_repo_ref(project))
    target = branch or project.branch
    commit = github.get_commit(metadata.ref, target)

    new_sha = commit.sha if commit else None
    changed = new_sha != project.commit_sha or target != project.branch
    snapshot = None
    if changed:
        snapshot = read_repository(github, metadata, new_sha) if commit else RepoSnapshot()

    _apply_metadata(project, metadata)
    _apply_version(project, target, commit, snapshot)
    project.sync_error = None
    db.commit()
    db.refresh(project)
    return changed


def sync_project(
    db: Session, github: GitHubClient, project_id: uuid.UUID, user: User, branch: str | None = None
) -> tuple[Project, bool]:
    """Aktualizace na žádost uživatele (tlačítko Aktualizovat). Smí jen autor projektu."""
    project = get_own_project(db, project_id, user, "Aktualizovat projekt")
    changed = refresh_project(db, github, project, branch)
    return project, changed
