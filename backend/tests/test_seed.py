"""Testy skriptu s ukázkovými daty (scripts/seed.py)."""

import importlib.util
import subprocess
import sys
from types import ModuleType

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import BACKEND_DIR, get_settings
from app.modules.ai.fake import FAKE_MODEL
from app.modules.ai.models import Analysis
from app.modules.project_config.models import ProjectConfig
from app.modules.projects.ai_state import get_ai_states
from app.modules.projects.models import Project
from app.modules.users.models import User


def load_seed() -> ModuleType:
    spec = importlib.util.spec_from_file_location("seed", BACKEND_DIR / "scripts" / "seed.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def seed_module() -> ModuleType:
    return load_seed()


def test_seed_creates_demo_user_and_projects(seed_module: ModuleType, db_session: Session) -> None:
    created = seed_module.seed(db_session)

    assert created == {"users": 1, "projects": 3, "analyses": 2}
    user = db_session.scalars(select(User)).one()
    assert user.email == "demo@example.cz"
    projects = db_session.scalars(select(Project)).all()
    assert {p.full_name for p in projects} == {
        "demo/fastapi-todo",
        "demo/react-portfolio",
        "demo/node-chat",
    }
    assert all(p.key_files for p in projects)


def test_seed_can_run_repeatedly(seed_module: ModuleType, db_session: Session) -> None:
    seed_module.seed(db_session)

    assert seed_module.seed(db_session) == {"users": 0, "projects": 0, "analyses": 0}
    assert len(db_session.scalars(select(Project)).all()) == 3
    assert len(db_session.scalars(select(Analysis)).all()) == 2


def test_seed_shows_finished_and_missing_analysis(
    seed_module: ModuleType, db_session: Session
) -> None:
    seed_module.seed(db_session)

    projects = {p.repo_name: p for p in db_session.scalars(select(Project))}
    configs = {c.project_id: c for c in db_session.scalars(select(ProjectConfig))}
    assert get_ai_states(db_session, list(projects.values())) == {
        projects["fastapi-todo"].id: "ready",
        projects["react-portfolio"].id: "ready",
        projects["node-chat"].id: "none",
    }
    # Každý projekt má vlastní technologie, ne třikrát totéž.
    assert "FastAPI" in configs[projects["fastapi-todo"].id].description
    assert "React" in configs[projects["react-portfolio"].id].description
    assert projects["node-chat"].primary_language == "JavaScript"


def test_seed_adds_analyses_to_existing_projects(
    seed_module: ModuleType, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Databáze z výstupu 1 už ukázkové projekty má, jen bez analýz."""
    with monkeypatch.context() as patch:
        patch.setattr(seed_module, "ANALYSED_REPOSITORIES", [])
        assert seed_module.seed(db_session) == {"users": 1, "projects": 3, "analyses": 0}

    assert seed_module.seed(db_session) == {"users": 0, "projects": 0, "analyses": 2}


def test_seed_keeps_existing_analysis(seed_module: ModuleType, db_session: Session) -> None:
    seed_module.seed(db_session)
    config = db_session.scalars(select(ProjectConfig)).first()
    assert config is not None
    config.description = "Můj popis"
    config.is_edited = True
    db_session.commit()

    seed_module.seed(db_session)

    db_session.refresh(config)
    assert config.description == "Můj popis"


def test_seed_does_not_use_real_ai(
    seed_module: ModuleType, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "anthropic_api_key", SecretStr("sk-ant-test"))

    seed_module.seed(db_session)

    assert {a.model for a in db_session.scalars(select(Analysis))} == {FAKE_MODEL}
    assert get_settings().ai_fake is False


def test_demo_user_can_log_in(
    seed_module: ModuleType, db_session: Session, client: TestClient
) -> None:
    seed_module.seed(db_session)

    response = client.post(
        "/api/auth/login",
        json={"email": seed_module.DEMO_EMAIL, "password": seed_module.DEMO_PASSWORD},
    )

    assert response.status_code == 200


def test_seed_refuses_production() -> None:
    result = subprocess.run(
        [sys.executable, "scripts/seed.py"],
        cwd=BACKEND_DIR,
        capture_output=True,
        text=True,
        env={
            "ENVIRONMENT": "production",
            "JWT_SECRET_KEY": "x" * 48,
            "REFRESH_COOKIE_SECURE": "true",
            # Proměnné prostředí mají přednost před lokálním .env (vývojové režimy vypnout).
            "GITHUB_FAKE": "false",
            "OAUTH_FAKE": "false",
            "PATH": "/usr/bin:/bin",
        },
    )

    assert result.returncode != 0
    assert "produkční" in result.stderr
