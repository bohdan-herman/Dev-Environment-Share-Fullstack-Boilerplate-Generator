"""Testy skriptu s ukázkovými daty (scripts/seed.py)."""

import importlib.util
import subprocess
import sys
from types import ModuleType

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import BACKEND_DIR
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

    assert created == {"users": 1, "projects": 3}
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

    assert seed_module.seed(db_session) == {"users": 0, "projects": 0}
    assert len(db_session.scalars(select(Project)).all()) == 3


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
