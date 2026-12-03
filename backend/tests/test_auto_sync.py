"""Testy automatické aktualizace projektů z GitHubu (plánovač na serveru)."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.main import create_app
from app.modules.projects import auto_sync
from app.modules.projects.auto_sync import (
    LOCK_ID,
    run_auto_sync_once,
    stale_projects,
    sync_stale_projects,
)
from app.modules.projects.github_client import (
    GitHubRateLimitError,
    GitHubUnavailableError,
    RepositoryNotFoundError,
)
from app.modules.projects.models import Project
from app.modules.users.models import User
from tests.test_projects_api import FakeGitHub

NOW = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)
INTERVAL = timedelta(hours=6)


@pytest.fixture
def owner(db_session: Session) -> User:
    user = User(email="jan@example.cz", username="jan", password_hash="hash")
    db_session.add(user)
    db_session.flush()
    return user


@pytest.fixture
def github() -> FakeGitHub:
    fake = FakeGitHub()
    for name in ("alfa", "beta", "gama"):
        fake.add("jan", name)
    fake.files = {"README.md": b"# Projekt\n"}
    return fake


def add(db: Session, owner: User, name: str, hours_ago: float, sha: str = "a" * 40) -> Project:
    project = Project(
        owner=owner,
        repo_url=f"https://github.com/jan/{name}",
        repo_owner="jan",
        repo_name=name,
        default_branch="main",
        commit_sha=sha,
        synced_at=NOW - timedelta(hours=hours_ago),
    )
    db.add(project)
    # V provozu jsou projekty uložené; rollback po chybě GitHubu je tak nesmaže.
    db.commit()
    return project


def run(db: Session, github: FakeGitHub, batch_size: int = 10) -> auto_sync.AutoSyncReport:
    return sync_stale_projects(db, github, interval=INTERVAL, batch_size=batch_size, now=NOW)


def test_only_stale_projects_are_selected_oldest_first(db_session: Session, owner: User) -> None:
    fresh = add(db_session, owner, "alfa", hours_ago=1)
    older = add(db_session, owner, "beta", hours_ago=30)
    old = add(db_session, owner, "gama", hours_ago=7)

    selected = stale_projects(db_session, NOW - INTERVAL, limit=10)

    assert selected == [older, old]
    assert fresh not in selected
    assert stale_projects(db_session, NOW - INTERVAL, limit=1) == [older]


def test_round_updates_stale_projects(db_session: Session, owner: User, github: FakeGitHub) -> None:
    unchanged = add(db_session, owner, "alfa", hours_ago=8)
    outdated = add(db_session, owner, "beta", hours_ago=9, sha="0" * 40)
    fresh = add(db_session, owner, "gama", hours_ago=1)

    report = run(db_session, github)

    assert (report.checked, report.updated, report.failed) == (2, 1, 0)
    assert outdated.commit_sha == "a" * 40
    assert outdated.file_tree[0]["path"] == "README.md"
    assert unchanged.synced_at > NOW - INTERVAL
    assert fresh.synced_at == NOW - timedelta(hours=1)


def test_batch_size_limits_one_round(db_session: Session, owner: User, github: FakeGitHub) -> None:
    for name in ("alfa", "beta", "gama"):
        add(db_session, owner, name, hours_ago=10)

    assert run(db_session, github, batch_size=2).checked == 2


def test_missing_repository_is_remembered_and_retried_later(
    db_session: Session, owner: User, github: FakeGitHub
) -> None:
    project = add(db_session, owner, "smazany", hours_ago=10)
    other = add(db_session, owner, "alfa", hours_ago=9, sha="0" * 40)

    report = run(db_session, github)

    assert (report.checked, report.updated, report.failed) == (2, 1, 1)
    db_session.refresh(project)
    assert project.sync_error == RepositoryNotFoundError.message
    # Do dalšího intervalu se projekt znovu nezkouší.
    assert project.synced_at == NOW
    assert other.commit_sha == "a" * 40


@pytest.mark.parametrize("error", [GitHubRateLimitError(), GitHubUnavailableError()])
def test_github_problem_stops_round_without_marking_projects(
    db_session: Session, owner: User, github: FakeGitHub, error: Exception
) -> None:
    project = add(db_session, owner, "alfa", hours_ago=10)
    github.error = error  # type: ignore[assignment]

    report = run(db_session, github)

    assert report.interrupted is True
    assert report.checked == 0
    db_session.refresh(project)
    assert project.sync_error is None
    assert project.synced_at == NOW - timedelta(hours=10)


def test_successful_update_clears_previous_error(
    db_session: Session, owner: User, github: FakeGitHub
) -> None:
    project = add(db_session, owner, "alfa", hours_ago=10)
    project.sync_error = "Repozitář neexistuje nebo není veřejný."
    db_session.flush()

    run(db_session, github)

    assert project.sync_error is None


def test_round_runs_only_once_at_a_time(db_engine: Engine, settings: Settings) -> None:
    """Když kolo běží v jiném procesu (drží zámek), další se nespustí."""
    with db_engine.connect() as other_process:
        other_process.scalar(text("SELECT pg_try_advisory_lock(:id)"), {"id": LOCK_ID})
        try:
            assert run_auto_sync_once(settings, db_engine, FakeGitHub()) is None
        finally:
            other_process.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": LOCK_ID})
            other_process.commit()


def test_round_releases_lock(db_engine: Engine, settings: Settings) -> None:
    # Testovací databáze nemá zastaralé projekty mimo transakce testů → kolo nic neudělá.
    report = run_auto_sync_once(
        settings.model_copy(update={"auto_sync_batch_size": 1}), db_engine, FakeGitHub()
    )

    assert report is not None
    with db_engine.connect() as conn:
        assert conn.scalar(text("SELECT pg_try_advisory_lock(:id)"), {"id": LOCK_ID}) is True
        conn.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": LOCK_ID})
        conn.commit()


# --- Zapnutí plánovače -------------------------------------------------------------


@pytest.mark.parametrize(
    ("environment", "enabled", "active"),
    [
        ("development", True, True),
        ("production", True, True),
        ("test", True, False),
        ("development", False, False),
    ],
)
def test_scheduler_is_active_outside_tests(environment: str, enabled: bool, active: bool) -> None:
    settings = Settings(
        _env_file=None,
        environment=environment,
        auto_sync_enabled=enabled,
        jwt_secret_key="x" * 32,
        refresh_cookie_secure=True,
    )

    assert settings.auto_sync_active is active


def test_app_starts_and_stops_scheduler(monkeypatch: pytest.MonkeyPatch) -> None:
    events: list[str] = []

    async def fake_loop(settings: Settings, engine: Engine) -> None:
        events.append("start")
        try:
            await asyncio.sleep(3600)
        finally:
            events.append("stop")

    monkeypatch.setattr(auto_sync, "auto_sync_loop", fake_loop)
    app = create_app(Settings(_env_file=None, environment="development"))

    with TestClient(app):
        pass

    assert events == ["start", "stop"]


def test_no_scheduler_in_tests(monkeypatch: pytest.MonkeyPatch, settings: Settings) -> None:
    called: list[bool] = []
    monkeypatch.setattr(auto_sync, "auto_sync_loop", lambda *args: called.append(True))

    with TestClient(create_app(settings)):
        pass

    assert called == []


def test_detail_shows_next_automatic_update(
    db_session: Session, owner: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.modules.projects.schemas import ProjectDetail

    project = add(db_session, owner, "alfa", hours_ago=1)
    monkeypatch.setattr(
        "app.modules.projects.schemas.get_settings",
        lambda: Settings(_env_file=None, environment="development", auto_sync_interval_minutes=120),
    )

    detail = ProjectDetail.from_project(project)

    assert detail.next_sync_at == project.synced_at + timedelta(minutes=120)
    assert detail.sync_error is None


def test_detail_without_scheduler_has_no_next_update(
    db_session: Session, owner: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.modules.projects.schemas import ProjectDetail

    monkeypatch.setattr(
        "app.modules.projects.schemas.get_settings",
        lambda: Settings(_env_file=None, environment="test"),
    )
    project = add(db_session, owner, "alfa", hours_ago=1)

    assert ProjectDetail.from_project(project).next_sync_at is None


def test_projects_are_unchanged_in_database_after_failed_check(
    db_session: Session, owner: User, github: FakeGitHub
) -> None:
    add(db_session, owner, "smazany", hours_ago=10)

    run(db_session, github)

    stored = db_session.scalars(select(Project)).one()
    assert stored.commit_sha == "a" * 40
