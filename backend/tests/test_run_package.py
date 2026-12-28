"""Testy balíčku ZIP pro lokální spuštění: obsah, práva souborů a přístup."""

import io
import shutil
import subprocess
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.database import get_db
from app.main import create_app
from app.modules.ai.fake import FAKE_RESULTS
from app.modules.ai.result import AnalysisResult
from app.modules.ai.templates import ConfigSource, build_config
from app.modules.project_config.models import ProjectConfig
from app.modules.projects.models import Project
from app.modules.runner.package import app_ports, required_variables
from app.modules.runner.scripts import AppPort
from app.modules.users.models import User
from tests.test_ai_api import add_project, error_code
from tests.test_projects_api import auth, make_user
from tests.test_runner_scripts import UP, Computer, free_port

ROOT = "devshare-jan-ukazka"
COMMIT = "c" * 40


@pytest.fixture
def api(settings: Settings, db_session: Session) -> Iterator[TestClient]:
    app = create_app(settings)
    app.dependency_overrides[get_db] = lambda: db_session
    with TestClient(app) as client:
        yield client


@pytest.fixture
def jan(db_session: Session) -> User:
    return make_user(db_session, "jan")


@pytest.fixture
def eva(db_session: Session) -> User:
    return make_user(db_session, "eva")


@pytest.fixture
def project(db_session: Session, jan: User) -> Project:
    return add_project(db_session, jan)


def config_files(**changes: Any) -> list[dict[str, str]]:
    result = AnalysisResult.model_validate(FAKE_RESULTS["python"] | changes)
    return [
        {"path": item.path, "content": item.content}
        for item in build_config(result, ConfigSource("devshare-jan_ukazka"))
    ]


def add_config(db: Session, project: Project, **changes: Any) -> ProjectConfig:
    values = {"commit_sha": COMMIT, "description": "Popis.", "files": config_files()} | changes
    config = ProjectConfig(project_id=project.id, **values)
    db.add(config)
    db.commit()
    return config


def download(api: TestClient, project: Project, user: User | None) -> Any:
    headers = auth(user) if user else {}
    return api.get(f"/api/projects/{project.id}/run-package", headers=headers)


def unzip(response: Any) -> dict[str, str]:
    assert response.status_code == 200
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert archive.testzip() is None
        return {
            name.removeprefix(f"{ROOT}/"): archive.read(name).decode("utf-8")
            for name in archive.namelist()
        }


# --- obsah --------------------------------------------------------------------------------


def test_package_contents(
    api: TestClient, db_session: Session, project: Project, jan: User
) -> None:
    config = add_config(db_session, project)

    response = download(api, project, jan)

    assert response.headers["content-type"] == "application/zip"
    assert response.headers["content-disposition"] == f'attachment; filename="{ROOT}.zip"'
    files = unzip(response)
    # Jen konfigurace, skripty a návod – žádný soubor z repozitáře (requirements.txt).
    assert files.keys() == {
        "NAVOD.txt",
        "start.sh",
        "stop.sh",
        "start.ps1",
        "stop.ps1",
        "docker-compose.yml",
        "Dockerfile",
        ".env.example",
    }
    for item in config.files:
        assert files[item["path"]] == item["content"]


def test_scripts_use_commit_of_config(
    api: TestClient, db_session: Session, project: Project, jan: User
) -> None:
    """Projekt už je na jiném commitu, konfigurace ale platí pro ten svůj."""
    add_config(db_session, project)
    assert project.commit_sha != COMMIT

    files = unzip(download(api, project, jan))

    for name in ("start.sh", "start.ps1", "NAVOD.txt"):
        assert COMMIT in files[name]
        assert "https://github.com/jan/ukazka" in files[name]
        assert project.commit_sha not in files[name]


def test_build_folders_are_checked_by_script(
    api: TestClient, db_session: Session, project: Project, jan: User
) -> None:
    files = config_files()
    files[0]["content"] = files[0]["content"].replace("context: ./repo", "context: ./repo/web")
    add_config(db_session, project, files=files)

    assert "for slozka in web; do" in unzip(download(api, project, jan))["start.sh"]


@pytest.mark.skipif(shutil.which("unzip") is None, reason="unzip není nainstalovaný")
def test_unpacked_files_have_right_permissions(
    api: TestClient, db_session: Session, project: Project, jan: User, tmp_path: Path
) -> None:
    add_config(db_session, project)
    (tmp_path / "balik.zip").write_bytes(download(api, project, jan).content)

    subprocess.run(["unzip", "-q", "balik.zip"], cwd=tmp_path, check=True)

    # Vše je v jedné složce, balíček se nerozsype mezi ostatní stažené soubory.
    assert sorted(item.name for item in tmp_path.iterdir()) == ["balik.zip", ROOT]
    modes = {item.name: item.stat().st_mode & 0o777 for item in (tmp_path / ROOT).iterdir()}
    assert modes.pop("start.sh") == modes.pop("stop.sh") == 0o755
    assert set(modes.values()) == {0o644}


@pytest.mark.skipif(shutil.which("unzip") is None, reason="unzip není nainstalovaný")
def test_downloaded_package_starts(
    api: TestClient, db_session: Session, project: Project, jan: User, tmp_path: Path
) -> None:
    """Stažený balíček se rozbalí a skript z něj projde až ke spuštění Dockeru."""
    computer = Computer(tmp_path, "sh")
    add_config(db_session, project, commit_sha=computer.commit({"requirements.txt": "fastapi"}))
    (tmp_path / "balik.zip").write_bytes(download(api, project, jan).content)
    subprocess.run(["unzip", "-q", "balik.zip"], cwd=tmp_path, check=True)
    computer.package = tmp_path / ROOT

    # Port 8000 může být na počítači, kde test běží, obsazený.
    result = computer.run(HOST_PORT_API=str(free_port()))

    assert result.returncode == 0, result.stderr
    assert (computer.package / "repo/requirements.txt").read_text() == "fastapi"
    assert (computer.package / ".env").exists()
    assert computer.docker_calls == [UP]


# --- návod --------------------------------------------------------------------------------


def test_guide(api: TestClient, db_session: Session, project: Project, jan: User) -> None:
    add_config(db_session, project)

    guide = unzip(download(api, project, jan))["NAVOD.txt"]

    assert guide.startswith("\ufeffSPUŠTĚNÍ PROJEKTU jan/ukazka\r\n")
    assert guide.count("\n") == guide.count("\r\n")
    assert "Spouštíte cizí kód" in guide
    assert "sh start.sh" in guide
    assert "powershell -ExecutionPolicy Bypass -File start.ps1" in guide
    assert "api: http://localhost:8000" in guide
    assert "HOST_PORT_API=8123" in guide


def test_guide_without_ports(
    api: TestClient, db_session: Session, project: Project, jan: User
) -> None:
    [service] = FAKE_RESULTS["python"]["services"]
    add_config(db_session, project, files=config_files(services=[service | {"port": None}]))

    guide = unzip(download(api, project, jan))["NAVOD.txt"]

    assert "v prohlížeči" not in guide
    assert "localhost" not in guide
    assert "port" not in guide


def test_app_ports() -> None:
    compose = """
services:
  web:
    build: {context: ./repo, dockerfile: ../Dockerfile}
    ports: ["127.0.0.1:${HOST_PORT_WEB:-3001}:3000", "127.0.0.1:9000:9000/tcp"]
  dns:
    build: {context: ./repo, dockerfile: ../Dockerfile}
    ports: ["127.0.0.1:5353:53/udp"]
  worker:
    build: {context: ./repo, dockerfile: ../Dockerfile}
  postgresql:
    image: postgres:17-alpine
    ports: ["127.0.0.1:5432:5432"]
"""

    ports = app_ports([{"path": "docker-compose.yml", "content": compose}])

    assert ports == [AppPort("web", 3001, "HOST_PORT_WEB"), AppPort("web", 9000, None)]
    assert ports[0].url == "http://localhost:3001"


def test_required_variables() -> None:
    env = """# Nastavení projektu pro místní spuštění.

# DOPLŇTE: Klíč ke Stripe
# (najdete ho v nastavení účtu)
STRIPE_KEY=
# DOPLŇTE: Klíč, který autor vyplnil
HOTOVY=abc
# Volitelné
PREZDIVKA=

# DOPLŇTE: S uvozovkami
TOKEN=""
BEZ_POZNAMKY=
"""

    assert required_variables([{"path": ".env.example", "content": env}]) == ["STRIPE_KEY", "TOKEN"]
    assert required_variables([]) == []


def test_script_checks_ports_and_variables(
    api: TestClient, db_session: Session, project: Project, jan: User
) -> None:
    secret = {"name": "STRIPE_API_KEY", "example": "", "description": "Stripe", "is_secret": True}
    add_config(db_session, project, files=config_files(environment=[secret]))

    script = unzip(download(api, project, jan))["start.sh"]

    assert "for polozka in 8000:HOST_PORT_API:api; do" in script
    assert "for promenna in STRIPE_API_KEY; do" in script


# --- přístup ------------------------------------------------------------------------------


def test_requires_login(api: TestClient, db_session: Session, project: Project) -> None:
    add_config(db_session, project)

    assert download(api, project, None).status_code == 401


def test_draft_of_someone_else_is_hidden(
    api: TestClient, db_session: Session, project: Project, eva: User
) -> None:
    add_config(db_session, project)

    response = download(api, project, eva)

    assert response.status_code == 404
    assert error_code(response) == "project_not_found"


def test_published_project_is_for_everyone(
    api: TestClient, db_session: Session, project: Project, jan: User, eva: User
) -> None:
    add_config(db_session, project)
    project.status = "published"
    db_session.commit()

    assert unzip(download(api, project, eva)) == unzip(download(api, project, jan))


def test_project_without_config(api: TestClient, project: Project, jan: User) -> None:
    response = download(api, project, jan)

    assert response.status_code == 409
    assert error_code(response) == "run_not_available"
    assert "AI analýza" in response.json()["error"]["message"]


@pytest.mark.parametrize("changes", [{"files": []}, {"commit_sha": None}])
def test_project_we_cannot_run(
    api: TestClient, db_session: Session, project: Project, jan: User, changes: dict[str, Any]
) -> None:
    add_config(db_session, project, **changes)

    response = download(api, project, jan)

    assert response.status_code == 409
    assert error_code(response) == "run_not_available"
