"""Testy modelu AI analýzy a migrace 0008."""

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from alembic import command
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.ai.models import ANALYSIS_STATUSES, Analysis
from app.modules.projects.models import Project
from app.modules.users.models import User
from tests.conftest import alembic_config

NOW = datetime(2026, 12, 12, 10, 0, tzinfo=UTC)
# Údaje, které k danému stavu patří.
STATUS_FIELDS: dict[str, dict[str, Any]] = {
    "pending": {},
    "running": {"started_at": NOW},
    "succeeded": {"started_at": NOW, "finished_at": NOW, "result": {"description": "Popis"}},
    "failed": {"started_at": NOW, "finished_at": NOW, "error_code": "ai_timeout"},
}


@pytest.fixture
def user(db_session: Session) -> User:
    user = User(email="jan@example.cz", username="jan", password_hash="hash")
    db_session.add(user)
    db_session.flush()
    return user


@pytest.fixture
def project(db_session: Session, user: User) -> Project:
    return add_project(db_session, user, "fastapi")


def add_project(db: Session, user: User, name: str) -> Project:
    project = Project(
        owner=user,
        repo_url=f"https://github.com/fastapi/{name}",
        repo_owner="fastapi",
        repo_name=name,
        default_branch="main",
    )
    db.add(project)
    db.flush()
    return project


def make_analysis(project: Project, status: str = "pending", **fields: Any) -> Analysis:
    return Analysis(
        project_id=project.id,
        user_id=project.owner_id,
        status=status,
        model="claude-opus-5-6",
        prompt_version="1",
        **{**STATUS_FIELDS.get(status, {}), **fields},
    )


# --- uložení ----------------------------------------------------------------------------


def test_defaults(db_session: Session, project: Project) -> None:
    analysis = Analysis(
        project_id=project.id, user_id=project.owner_id, model="claude-opus-5-6", prompt_version="1"
    )
    db_session.add(analysis)
    db_session.flush()
    db_session.refresh(analysis)

    assert isinstance(analysis.id, uuid.UUID)
    assert analysis.status == "pending"
    assert analysis.is_active is True
    assert (analysis.input_tokens, analysis.output_tokens) == (0, 0)
    assert analysis.created_at is not None
    assert analysis.commit_sha is None
    assert analysis.result is None
    assert analysis.error_code is None
    assert analysis.started_at is None
    assert analysis.finished_at is None
    assert analysis.project is project


@pytest.mark.parametrize("status", ANALYSIS_STATUSES)
def test_every_status_can_be_stored(db_session: Session, project: Project, status: str) -> None:
    db_session.add(make_analysis(project, status))
    db_session.flush()
    db_session.expunge_all()

    analysis = db_session.scalars(select(Analysis)).one()
    assert analysis.status == status
    assert analysis.is_active is (status in {"pending", "running"})


def test_result_is_stored_as_json(db_session: Session, project: Project) -> None:
    result = {"description": "Český popis 🐎", "services": [{"name": "api", "port": 8000}]}
    db_session.add(make_analysis(project, "succeeded", result=result))
    db_session.flush()
    db_session.expunge_all()

    assert db_session.scalars(select(Analysis)).one().result == result
    port = db_session.scalar(text("SELECT result->'services'->0->>'port' FROM analyses"))
    assert port == "8000"


def test_missing_result_is_sql_null(db_session: Session, project: Project) -> None:
    """None se nesmí uložit jako JSON null – kontrola výsledku by pak neplatila."""
    db_session.add(make_analysis(project, "pending", result=None))
    db_session.flush()

    assert db_session.scalar(text("SELECT result IS NULL FROM analyses")) is True


# --- omezení ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("status", "fields", "constraint"),
    [
        ("hotovo", {}, "ck_analyses_status"),
        ("succeeded", {"result": None}, "ck_analyses_result"),
        ("running", {"result": {"description": "x"}}, "ck_analyses_result"),
        ("failed", {"error_code": None}, "ck_analyses_error_code"),
        ("succeeded", {"error_code": "ai_timeout"}, "ck_analyses_error_code"),
        ("succeeded", {"finished_at": None}, "ck_analyses_finished_at"),
        ("failed", {"finished_at": None}, "ck_analyses_finished_at"),
        ("running", {"finished_at": NOW}, "ck_analyses_finished_at"),
        ("pending", {"input_tokens": -1}, "ck_analyses_tokens_non_negative"),
        ("pending", {"output_tokens": -1}, "ck_analyses_tokens_non_negative"),
    ],
)
def test_inconsistent_data_are_rejected(
    db_session: Session, project: Project, status: str, fields: dict[str, Any], constraint: str
) -> None:
    db_session.add(make_analysis(project, status, **fields))

    with pytest.raises(IntegrityError, match=constraint):
        db_session.flush()


@pytest.mark.parametrize("field", ["user_id", "model", "prompt_version"])
def test_required_fields(db_session: Session, project: Project, field: str) -> None:
    analysis = make_analysis(project)
    setattr(analysis, field, None)
    db_session.add(analysis)

    with pytest.raises(IntegrityError, match=field):
        db_session.flush()


# --- jedna běžící analýza na projekt ----------------------------------------------------


@pytest.mark.parametrize("first", ["pending", "running"])
@pytest.mark.parametrize("second", ["pending", "running"])
def test_only_one_active_analysis_per_project(
    db_session: Session, project: Project, first: str, second: str
) -> None:
    db_session.add(make_analysis(project, first))
    db_session.flush()

    db_session.add(make_analysis(project, second))
    with pytest.raises(IntegrityError, match="uq_analyses_active_project"):
        db_session.flush()


def test_new_analysis_can_start_after_finished_ones(db_session: Session, project: Project) -> None:
    db_session.add_all(
        [make_analysis(project, status) for status in ("succeeded", "succeeded", "failed")]
    )
    db_session.add(make_analysis(project))
    db_session.flush()

    assert len(db_session.scalars(select(Analysis)).all()) == 4


def test_different_projects_can_be_analysed_at_once(
    db_session: Session, user: User, project: Project
) -> None:
    other = add_project(db_session, user, "typer")
    db_session.add_all([make_analysis(project, "running"), make_analysis(other, "running")])
    db_session.flush()

    assert len(db_session.scalars(select(Analysis)).all()) == 2


# --- mazání -----------------------------------------------------------------------------


@pytest.mark.parametrize("status", ["running", "succeeded"])
def test_analysis_remains_after_project_is_deleted(
    db_session: Session, user: User, project: Project, status: str
) -> None:
    """Jinak by šel měsíční limit obejít smazáním a novým přidáním projektu."""
    db_session.add(make_analysis(project, status))
    db_session.flush()
    user_id = user.id

    db_session.delete(project)
    db_session.flush()
    db_session.expunge_all()

    analysis = db_session.scalars(select(Analysis)).one()
    assert analysis.project_id is None
    assert analysis.user_id == user_id
    assert analysis.status == status


def test_running_analyses_of_deleted_projects_do_not_collide(
    db_session: Session, user: User, project: Project
) -> None:
    other = add_project(db_session, user, "typer")
    db_session.add_all([make_analysis(project, "running"), make_analysis(other, "running")])
    db_session.flush()

    db_session.execute(text("DELETE FROM projects"))

    assert db_session.scalar(text("SELECT count(*) FROM analyses WHERE project_id IS NULL")) == 2


def test_analyses_are_deleted_with_account(
    db_session: Session, user: User, project: Project
) -> None:
    db_session.add(make_analysis(project, "succeeded"))
    db_session.flush()

    db_session.execute(text("DELETE FROM users WHERE id = :id"), {"id": user.id})

    assert db_session.scalar(text("SELECT count(*) FROM analyses")) == 0


# --- migrace 0008 -----------------------------------------------------------------------


def test_migration_0008_upgrade_and_downgrade(empty_database: str) -> None:
    config = alembic_config(empty_database)
    engine = create_engine(empty_database)
    try:
        command.upgrade(config, "0008")
        inspector = inspect(engine)
        assert {column["name"] for column in inspector.get_columns("analyses")} == {
            "id",
            "project_id",
            "user_id",
            "status",
            "commit_sha",
            "model",
            "prompt_version",
            "result",
            "error_code",
            "input_tokens",
            "output_tokens",
            "created_at",
            "started_at",
            "finished_at",
        }
        assert {index["name"] for index in inspector.get_indexes("analyses")} == {
            "ix_analyses_project_id",
            "ix_analyses_user_id_created_at",
            "uq_analyses_active_project",
        }

        command.downgrade(config, "0007")
        tables = inspect(engine).get_table_names()
        assert "analyses" not in tables
        assert "projects" in tables

        command.upgrade(config, "0008")
        assert "analyses" in inspect(engine).get_table_names()
    finally:
        engine.dispose()


def test_model_and_migration_have_same_constraints(db_session: Session) -> None:
    """alembic check neporovnává CHECK ani podmínku indexu, proto je kontroluje tento test."""
    in_database = set(
        db_session.scalars(
            text(
                "SELECT conname FROM pg_constraint "
                "WHERE conrelid = 'analyses'::regclass AND contype = 'c'"
            )
        )
    )
    in_model = {
        str(constraint.name)
        for constraint in Analysis.__table__.constraints  # type: ignore[attr-defined]
        if str(constraint.name).startswith("ck_")
    }
    assert in_database == in_model

    index = db_session.scalar(
        text("SELECT indexdef FROM pg_indexes WHERE indexname = 'uq_analyses_active_project'")
    )
    assert "UNIQUE" in index
    assert "pending" in index and "running" in index
