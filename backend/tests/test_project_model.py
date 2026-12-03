"""Testy rozšířeného modelu projektu (etapa 20) a migrace 0003."""

import uuid
from collections.abc import Iterator

import pytest
from alembic import command
from sqlalchemy import Engine, create_engine, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.projects.models import Project
from app.modules.users.models import User
from tests.conftest import alembic_config


@pytest.fixture
def owner(db_session: Session) -> User:
    user = User(email="jan@example.cz", username="jan", password_hash="hash")
    db_session.add(user)
    db_session.flush()
    return user


def make_project(owner: User, url: str = "https://github.com/fastapi/fastapi", **fields) -> Project:
    repo_owner, repo_name = url.rstrip("/").split("/")[-2:]
    return Project(
        owner=owner,
        repo_url=url,
        repo_owner=repo_owner,
        repo_name=repo_name,
        default_branch="main",
        **fields,
    )


# --- Výchozí hodnoty a uložení dat ---------------------------------------------


def test_defaults(db_session: Session, owner: User) -> None:
    project = make_project(owner)
    db_session.add(project)
    db_session.flush()
    db_session.refresh(project)

    assert project.status == "draft"
    assert project.stars == 0
    assert project.file_tree == []
    assert project.key_files == []
    assert project.tree_truncated is False
    assert project.description is None
    assert project.license_spdx is None
    assert project.updated_at is not None
    assert project.full_name == "fastapi/fastapi"


def test_metadata_and_json_are_stored(db_session: Session, owner: User) -> None:
    tree = [{"path": "README.md", "type": "file", "size": 10}, {"path": "src", "type": "dir"}]
    key_files = [
        {
            "path": "README.md",
            "size": 10,
            "content": "# Ahoj 🐎",
            "truncated": False,
            "skipped": None,
        }
    ]
    db_session.add(
        make_project(
            owner,
            description="Rychlý framework",
            primary_language="Python",
            license_spdx="MIT",
            stars=105000,
            file_tree=tree,
            key_files=key_files,
            tree_truncated=True,
        )
    )
    db_session.flush()
    db_session.expunge_all()

    project = db_session.scalars(select(Project)).one()
    assert project.description == "Rychlý framework"
    assert project.primary_language == "Python"
    assert project.license_spdx == "MIT"
    assert project.stars == 105000
    assert project.file_tree == tree
    assert project.key_files == key_files
    assert project.tree_truncated is True


def test_json_can_be_queried_in_database(db_session: Session, owner: User) -> None:
    db_session.add(make_project(owner, key_files=[{"path": "package.json", "content": "{}"}]))
    db_session.flush()

    path = db_session.scalar(text("SELECT key_files->0->>'path' FROM projects"))

    assert path == "package.json"


# --- Omezení v databázi --------------------------------------------------------


@pytest.mark.parametrize(
    "second_url",
    ["https://github.com/fastapi/fastapi", "https://github.com/FastAPI/FastAPI"],
    ids=["stejny-odkaz", "jina-velikost-pismen"],
)
def test_same_user_cannot_add_repository_twice(
    db_session: Session, owner: User, second_url: str
) -> None:
    db_session.add(make_project(owner))
    db_session.flush()

    db_session.add(make_project(owner, url=second_url))
    with pytest.raises(IntegrityError, match="uq_projects_owner_repo_url"):
        db_session.flush()


def test_different_users_can_add_same_repository(db_session: Session, owner: User) -> None:
    other = User(email="eva@example.cz", username="eva", password_hash="hash")
    db_session.add_all([make_project(owner), make_project(other)])
    db_session.flush()

    assert len(db_session.scalars(select(Project)).all()) == 2


def test_user_can_add_different_repositories(db_session: Session, owner: User) -> None:
    db_session.add_all(
        [
            make_project(owner, "https://github.com/fastapi/fastapi"),
            make_project(owner, "https://github.com/fastapi/typer"),
        ]
    )
    db_session.flush()

    assert len(owner.projects) == 2


@pytest.mark.parametrize("status", ["smazany", "PUBLISHED", ""])
def test_invalid_status_is_rejected(db_session: Session, owner: User, status: str) -> None:
    db_session.add(make_project(owner, status=status))

    with pytest.raises(IntegrityError, match="ck_projects_status"):
        db_session.flush()


def test_published_status_is_allowed(db_session: Session, owner: User) -> None:
    db_session.add(make_project(owner, status="published"))
    db_session.flush()


def test_negative_stars_are_rejected(db_session: Session, owner: User) -> None:
    db_session.add(make_project(owner, stars=-1))

    with pytest.raises(IntegrityError, match="ck_projects_stars_non_negative"):
        db_session.flush()


@pytest.mark.parametrize("column", ["repo_owner", "repo_name", "default_branch"])
def test_required_columns(db_session: Session, owner: User, column: str) -> None:
    project = make_project(owner)
    setattr(project, column, None)
    db_session.add(project)

    with pytest.raises(IntegrityError):
        db_session.flush()


# --- Migrace 0003 --------------------------------------------------------------


@pytest.fixture
def migration_db(empty_database: str) -> Iterator[tuple[str, Engine]]:
    engine = create_engine(empty_database)
    try:
        yield empty_database, engine
    finally:
        engine.dispose()


def project_columns(engine: Engine) -> set[str]:
    return {column["name"] for column in inspect(engine).get_columns("projects")}


def test_migration_0003_fills_existing_projects(migration_db: tuple[str, Engine]) -> None:
    """Projekt uložený před migrací (jen s repo_url) dostane vlastníka a název z odkazu."""
    url, engine = migration_db
    config = alembic_config(url)
    command.upgrade(config, "0002")
    user_id, project_id = uuid.uuid4(), uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO users (id, email, username, password_hash) "
                "VALUES (:id, 'a@b.cz', 'a', 'h')"
            ),
            {"id": user_id},
        )
        conn.execute(
            text("INSERT INTO projects (id, owner_id, repo_url) VALUES (:id, :owner, :url)"),
            {"id": project_id, "owner": user_id, "url": "https://github.com/fastapi/typer"},
        )

    command.upgrade(config, "0003")

    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT repo_owner, repo_name, default_branch, status, stars, file_tree "
                "FROM projects"
            )
        ).one()
    assert tuple(row) == ("fastapi", "typer", "main", "draft", 0, [])


def test_migration_0003_downgrade_removes_columns(migration_db: tuple[str, Engine]) -> None:
    url, engine = migration_db
    config = alembic_config(url)

    command.upgrade(config, "0003")
    assert {"repo_owner", "file_tree", "key_files", "status"} <= project_columns(engine)

    command.downgrade(config, "0002")
    assert project_columns(engine) == {"id", "owner_id", "repo_url", "created_at"}


# --- Sledovaná větev a commit (migrace 0004) ----------------------------------------


def test_tracked_branch_defaults_to_default_branch(db_session: Session, owner: User) -> None:
    project = make_project(owner)
    db_session.add(project)
    db_session.flush()
    db_session.refresh(project)

    assert project.branch == "main"
    assert project.commit_sha is None
    assert project.synced_at is not None


def test_tracked_branch_can_differ(db_session: Session, owner: User) -> None:
    project = make_project(owner, branch="vyvoj", commit_sha="a" * 40)
    db_session.add(project)
    db_session.flush()

    assert (project.branch, project.commit_sha) == ("vyvoj", "a" * 40)


def test_migration_0004_fills_branch_and_sync_time(migration_db: tuple[str, Engine]) -> None:
    """Existující projekt sleduje svou výchozí větev, commit zatím neznáme."""
    url, engine = migration_db
    config = alembic_config(url)
    command.upgrade(config, "0003")
    user_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO users (id, email, username, password_hash) "
                "VALUES (:id, 'a@b.cz', 'a', 'h')"
            ),
            {"id": user_id},
        )
        conn.execute(
            text(
                "INSERT INTO projects (id, owner_id, repo_url, repo_owner, repo_name, "
                "default_branch, created_at) VALUES (:id, :owner, :url, 'a', 'b', 'master', "
                "'2026-11-25T10:00:00+00:00')"
            ),
            {"id": uuid.uuid4(), "owner": user_id, "url": "https://github.com/a/b"},
        )

    command.upgrade(config, "0004")

    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT branch, commit_sha, synced_at = created_at FROM projects")
        ).one()
    assert tuple(row) == ("master", None, True)


def test_migration_0004_downgrade_removes_columns(migration_db: tuple[str, Engine]) -> None:
    url, engine = migration_db
    config = alembic_config(url)

    command.upgrade(config, "0004")
    assert {"branch", "commit_sha", "commit_date", "synced_at"} <= project_columns(engine)

    command.downgrade(config, "0003")
    assert "branch" not in project_columns(engine)
    assert "synced_at" not in project_columns(engine)


def test_migration_0005_adds_sync_error(migration_db: tuple[str, Engine]) -> None:
    url, engine = migration_db
    config = alembic_config(url)

    command.upgrade(config, "0005")
    assert "sync_error" in project_columns(engine)

    command.downgrade(config, "0004")
    assert "sync_error" not in project_columns(engine)
