"""Testy konfigurace projektu: vznik po analýze, ruční úprava, obnovení a migrace 0009."""

import threading
import time
from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, delete, inspect, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.main import create_app
from app.modules.ai.fake import FAKE_RESULTS
from app.modules.ai.models import Analysis
from app.modules.ai.router import get_analysis_runner
from app.modules.ai.service import create_analysis, run_analysis
from app.modules.project_config.models import ProjectConfig
from app.modules.project_config.service import store_ai_version
from app.modules.projects.models import Project
from app.modules.users.models import User
from tests.conftest import alembic_config
from tests.test_ai_api import ManualRunner, add_analysis, add_project, error_code
from tests.test_projects_api import auth, make_user

UNSAFE = "name: devshare-jan_ukazka\nservices: {api: {image: python, privileged: true}}"
BUILD = (
    "name: devshare-jan_ukazka\n"
    "services: {{api: {{build: {{context: {}, dockerfile: {}Dockerfile}}}}}}"
)


@pytest.fixture(autouse=True)
def fake_ai(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "ai_fake", True)


@pytest.fixture
def runner(db_session: Session) -> ManualRunner:
    return ManualRunner(db_session)


@pytest.fixture
def api(settings: Settings, db_session: Session, runner: ManualRunner) -> Iterator[TestClient]:
    def fresh_db() -> Session:
        db_session.expire_all()
        return db_session

    app = create_app(settings)
    app.dependency_overrides[get_db] = fresh_db
    app.dependency_overrides[get_analysis_runner] = lambda: runner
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


class Config:
    """Zkratky pro volání API konfigurace jednoho projektu."""

    def __init__(self, api: TestClient, runner: ManualRunner, project: Project, user: User) -> None:
        self.api, self.runner, self.user = api, runner, user
        self.project_url = f"/api/projects/{project.id}"
        self.url = f"{self.project_url}/config"

    def analyse(self) -> dict[str, Any]:
        started = self.api.post(f"{self.project_url}/analyses", headers=auth(self.user))
        assert started.status_code == 202
        self.runner.finish()
        url = f"{self.project_url}/analyses/{started.json()['id']}"
        return self.api.get(url, headers=auth(self.user)).json()

    def get(self) -> dict[str, Any]:
        response = self.api.get(self.url, headers=auth(self.user))
        assert response.status_code == 200
        return response.json()

    def put(self, user: User | None = None, **changes: Any) -> Any:
        data = {key: self.get()[key] for key in ("description", "files", "updated_at")}
        return self.api.put(self.url, json=data | changes, headers=auth(user or self.user))

    def put_file(self, path: str, content: str) -> Any:
        files = [item for item in self.get()["files"] if item["path"] != path]
        return self.put(files=[*files, {"path": path, "content": content}])

    def restore(self, user: User | None = None) -> Any:
        return self.api.post(f"{self.url}/restore", headers=auth(user or self.user))


@pytest.fixture
def config(api: TestClient, runner: ManualRunner, project: Project, jan: User) -> Config:
    return Config(api, runner, project, jan)


# --- vznik po analýze -------------------------------------------------------------------


def test_config_is_created_by_analysis(config: Config, project: Project) -> None:
    missing = config.api.get(config.url, headers=auth(config.user))
    assert missing.status_code == 404
    assert error_code(missing) == "config_not_found"

    analysis = config.analyse()

    current = config.get()
    assert current["description"] == FAKE_RESULTS["python"]["description"]
    assert current["files"] == analysis["result"]["files"]
    assert len(current["files"]) == 3
    assert current["analysis_id"] == analysis["id"]
    assert current["commit_sha"] == "a" * 40
    assert current["is_edited"] is False


def test_config_says_where_project_runs(config: Config, db_session: Session) -> None:
    config.analyse()

    assert config.get()["can_run"] is True
    assert config.get()["addresses"] == [{"service": "api", "url": "http://localhost:8000"}]

    changed = config.get()["files"][0]["content"].replace(":-8000}", ":-8123}")
    saved = config.put_file("docker-compose.yml", changed).json()
    assert saved["addresses"] == [{"service": "api", "url": "http://localhost:8123"}]

    stored = db_session.scalars(select(ProjectConfig)).one()
    stored.commit_sha = None
    db_session.commit()
    assert config.get()["can_run"] is False

    stored.files = []
    stored.commit_sha = "a" * 40
    db_session.commit()
    assert config.get()["can_run"] is False
    assert config.get()["addresses"] == []


def test_failed_analysis_does_not_change_config(
    config: Config, monkeypatch: pytest.MonkeyPatch
) -> None:
    config.analyse()
    before = config.get()
    monkeypatch.setattr("app.modules.ai.service.build_config", lambda *_: 1 / 0)

    assert config.analyse()["status"] == "failed"
    assert config.get() == before


def test_new_analysis_replaces_unedited_config(config: Config, db_session: Session) -> None:
    config.analyse()
    db_session.scalars(select(Project)).one().commit_sha = "b" * 40
    db_session.commit()

    second = config.analyse()

    assert config.get()["analysis_id"] == second["id"]
    assert config.get()["commit_sha"] == "b" * 40


def test_new_analysis_keeps_manual_edits(config: Config, db_session: Session) -> None:
    first = config.analyse()
    edited = config.put(description="Můj popis.").json()
    db_session.scalars(select(Project)).one().commit_sha = "b" * 40
    db_session.commit()

    second = config.analyse()

    assert second["status"] == "succeeded"
    assert config.get() == edited
    assert edited["analysis_id"] == first["id"]


def set_commit(db: Session, sha: str | None) -> None:
    db.scalars(select(Project)).one().commit_sha = sha
    db.commit()


def make_older(db: Session) -> None:
    """Celý test běží v jedné transakci, analýzy by jinak měly stejný čas vzniku."""
    db.execute(update(Analysis).values(created_at=Analysis.created_at - timedelta(hours=1)))
    db.commit()


def summary(config: Config, user: User | None = None) -> dict[str, Any]:
    response = config.api.get(config.project_url, headers=auth(user or config.user))
    return response.json()["ai_summary"]


def test_config_is_outdated_until_new_analysis(config: Config, db_session: Session) -> None:
    config.analyse()
    assert summary(config)["is_outdated"] is False

    set_commit(db_session, "b" * 40)
    assert summary(config)["is_outdated"] is True

    make_older(db_session)
    config.analyse()
    assert summary(config)["is_outdated"] is False
    assert summary(config)["newer_analysis"] is None


def test_unknown_commit_is_not_outdated(config: Config, db_session: Session) -> None:
    config.analyse()
    set_commit(db_session, None)

    assert summary(config)["is_outdated"] is False


def test_result_without_known_commit_is_outdated(config: Config, db_session: Session) -> None:
    set_commit(db_session, None)
    config.analyse()
    set_commit(db_session, "b" * 40)

    assert summary(config)["is_outdated"] is True


def test_newer_analysis_waits_for_confirmation(config: Config, db_session: Session) -> None:
    config.analyse()
    make_older(db_session)
    config.put(description="Můj popis.")
    set_commit(db_session, "b" * 40)
    second = config.analyse()

    waiting = summary(config)
    # Platí dál ruční úprava staré verze, nový výsledek jen čeká.
    assert waiting["description"] == "Můj popis."
    assert waiting["commit_sha"] == "a" * 40
    assert waiting["is_outdated"] is True
    assert waiting["newer_analysis"] == {
        "commit_sha": "b" * 40,
        "created_at": second["finished_at"],
        "is_outdated": False,
    }

    set_commit(db_session, "c" * 40)
    assert summary(config)["newer_analysis"]["is_outdated"] is True

    set_commit(db_session, "b" * 40)
    config.restore()
    used = summary(config)
    assert used["commit_sha"] == "b" * 40
    assert used["is_outdated"] is False
    assert used["newer_analysis"] is None


def test_newer_analysis_is_offered_after_reverting_edit_by_hand(
    config: Config, db_session: Session
) -> None:
    config.analyse()
    original = config.get()["description"]
    make_older(db_session)
    config.put(description="Můj popis.")
    config.analyse()

    assert config.put(description=original).json()["is_edited"] is False
    # Platí text staré analýzy, novější výsledek se nesmí ztratit z dohledu.
    assert summary(config)["newer_analysis"] is not None


def test_failed_analysis_is_not_newer_result(
    config: Config, monkeypatch: pytest.MonkeyPatch
) -> None:
    config.analyse()
    config.put(description="Můj popis.")
    monkeypatch.setattr("app.modules.ai.service.build_config", lambda *_: 1 / 0)
    assert config.analyse()["status"] == "failed"

    assert summary(config)["newer_analysis"] is None


def test_newer_analysis_is_visible_only_to_author(
    config: Config, db_session: Session, eva: User, project: Project
) -> None:
    config.analyse()
    make_older(db_session)
    config.put(description="Můj popis.")
    config.analyse()
    project.status = "published"
    set_commit(db_session, "b" * 40)

    assert summary(config)["newer_analysis"] is not None
    foreign = summary(config, eva)
    assert foreign["newer_analysis"] is None
    assert foreign["is_outdated"] is True


# --- ruční úprava -----------------------------------------------------------------------


def test_manual_edit(config: Config, db_session: Session) -> None:
    analysis = config.analyse()
    before = config.get()

    response = config.put_file(".env.example", "PORT_NAVIC=1\r\n")

    assert response.status_code == 200
    saved = response.json()
    assert saved == config.get()
    assert saved["is_edited"] is True
    assert saved["updated_at"] > before["updated_at"]
    assert {"path": ".env.example", "content": "PORT_NAVIC=1\n"} in saved["files"]
    # Výsledek AI zůstává.
    stored = db_session.scalars(select(Analysis)).one()
    assert stored.result is not None
    assert stored.result["files"] == analysis["result"]["files"] == before["files"]


def test_saving_without_change_is_not_edit(config: Config) -> None:
    config.analyse()
    original = config.get()

    assert config.put().json()["is_edited"] is False
    assert config.put(description="Jiný.").json()["is_edited"] is True
    assert config.put(description=original["description"]).json()["is_edited"] is False


def test_edited_description_is_in_project_detail(
    config: Config, db_session: Session, eva: User, project: Project
) -> None:
    analysis = config.analyse()
    config.put(description="  Můj\r\npopis\u202e.  ")
    project.status = "published"
    db_session.commit()

    for user in (config.user, eva):
        detail = config.api.get(config.project_url, headers=auth(user)).json()
        assert detail["ai_summary"]["description"] == "Můj\npopis."
        assert detail["ai_summary"]["technologies"] == analysis["result"]["technologies"]


def test_detail_matches_kept_edit_after_new_analysis(
    config: Config, monkeypatch: pytest.MonkeyPatch
) -> None:
    config.analyse()
    config.put(description="Můj popis.")
    monkeypatch.setitem(FAKE_RESULTS, "python", FAKE_RESULTS["react"])
    config.analyse()

    summary = config.api.get(config.project_url, headers=auth(config.user)).json()["ai_summary"]

    # Popis i technologie patří ke stejné analýze.
    assert summary["description"] == "Můj popis."
    assert summary["project_type"] == "python"


def test_unsafe_edit_is_rejected(config: Config) -> None:
    config.analyse()
    before = config.get()

    response = config.put_file("docker-compose.yml", UNSAFE)

    assert response.status_code == 422
    assert error_code(response) == "unsafe_config"
    assert response.json()["error"]["details"] == [
        {
            "path": "docker-compose.yml",
            "message": "Služba „api“: Nastavení „privileged“ není povolené.",
        }
    ]
    assert config.get() == before


def test_missing_compose_is_rejected(config: Config) -> None:
    config.analyse()

    response = config.put(files=[{"path": "Dockerfile", "content": "FROM python"}])

    assert "Chybí soubor docker-compose.yml" in response.text


def test_description_of_project_without_files(
    config: Config, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(FAKE_RESULTS, "python", FAKE_RESULTS["python"] | {"services": []})
    config.analyse()
    assert config.get()["files"] == []

    assert config.put(description="Můj popis.").json()["description"] == "Můj popis."


@pytest.mark.parametrize(
    "changes",
    [
        {"description": ""},
        {"description": " \n\u200b "},
        {"description": "x" * 5001},
        {"description": None},
        {"files": None},
        {"files": [{"path": "x" * 101, "content": ""}]},
        {"files": [{"path": "Dockerfile"}]},
        {"updated_at": None},
        {"updated_at": "2026-12-20T10:00:00"},
    ],
)
def test_invalid_data(config: Config, changes: dict[str, Any]) -> None:
    config.analyse()

    response = config.put(**changes)

    assert response.status_code == 422
    assert error_code(response) == "validation_error"


@pytest.mark.parametrize("character", ["\\u0000", "\\ud800"])
def test_characters_that_database_cannot_store(config: Config, character: str) -> None:
    config.analyse()

    def put(description: str, env: str) -> Any:
        body = (
            f'{{"description": "{description}", "updated_at": "{config.get()["updated_at"]}",'
            '"files": [{"path": "docker-compose.yml", "content": "services: {a: {image: node}}"},'
            f'{{"path": ".env.example", "content": "{env}"}}]}}'
        )
        headers = auth(config.user) | {"Content-Type": "application/json"}
        return config.api.put(config.url, content=body, headers=headers)

    # Popis se vyčistí nebo odmítne, soubor s takovým znakem neprojde nikdy.
    described = put(f"a{character}b", "")
    assert described.status_code == 422 or described.json()["description"] == "ab"
    assert error_code(put("Popis.", f"# {character}")) == "unsafe_config"


# --- souběžné změny ---------------------------------------------------------------------


def test_edit_of_old_version_is_rejected(config: Config) -> None:
    config.analyse()
    old = config.get()
    assert config.put(description="První okno.").status_code == 200

    response = config.put(description="Druhé okno.", updated_at=old["updated_at"])

    assert response.status_code == 409
    assert error_code(response) == "config_changed"
    assert config.get()["description"] == "První okno."


def test_edit_started_before_new_analysis_is_rejected(config: Config) -> None:
    config.analyse()
    old = config.get()
    config.analyse()

    assert config.put(updated_at=old["updated_at"]).status_code == 409


# --- složky a starší commit -------------------------------------------------------------


def test_build_folder_must_exist(config: Config, db_session: Session, project: Project) -> None:
    config.analyse()
    project.file_tree = [*project.file_tree, {"path": "api/main.py", "type": "file", "size": 1}]
    db_session.commit()

    def put(folder: str) -> int:
        prefix = "../" * (folder.count("/") + 1)
        return config.put_file("docker-compose.yml", BUILD.format(folder, prefix)).status_code

    assert put("repo/api") == 200
    assert put("repo/odkaz") == 422

    # Projekt přešel na jiný commit: o složce api už pro starou verzi nic nevíme jistě,
    # ale uložená konfigurace ji používá, takže byla ověřená.
    project.commit_sha = "b" * 40
    project.file_tree = [{"path": "nova/main.py", "type": "file", "size": 1}]
    db_session.commit()
    assert put("repo/nova") == 422
    assert put("repo/api") == 200
    assert put("repo") == 200


# --- návrat k verzi od AI ---------------------------------------------------------------


def test_restore(config: Config) -> None:
    analysis = config.analyse()
    config.put_file(".env.example", "A=1")
    config.put(description="Můj popis.")

    response = config.restore()

    assert response.status_code == 200
    restored = response.json()
    assert restored == config.get()
    assert restored["description"] == analysis["result"]["description"]
    assert restored["files"] == analysis["result"]["files"]
    assert restored["is_edited"] is False


def test_restore_uses_latest_successful_analysis(
    config: Config, db_session: Session, project: Project
) -> None:
    config.analyse()
    config.put(description="Můj popis.")
    project.commit_sha = "b" * 40
    # V testu běží vše v jedné transakci, databáze by oběma analýzám dala stejný čas.
    db_session.scalars(select(Analysis)).one().created_at -= timedelta(days=1)
    db_session.commit()
    newer = config.analyse()
    add_analysis(db_session, project, "failed")

    restored = config.restore().json()

    assert restored["analysis_id"] == newer["id"]
    assert restored["commit_sha"] == "b" * 40


def test_restore_without_analysis(config: Config) -> None:
    response = config.restore()

    assert response.status_code == 404
    assert error_code(response) == "config_not_found"


# --- oprávnění --------------------------------------------------------------------------


def test_login_is_required(config: Config) -> None:
    for method, url in (("GET", ""), ("PUT", ""), ("POST", "/restore")):
        assert config.api.request(method, config.url + url).status_code == 401


@pytest.mark.parametrize(
    ("status", "read", "write"), [("draft", 404, 404), ("published", 200, 403)]
)
def test_foreign_project(
    config: Config,
    db_session: Session,
    project: Project,
    eva: User,
    status: str,
    read: int,
    write: int,
) -> None:
    config.analyse()
    project.status = status
    db_session.commit()
    before = config.get()

    assert config.api.get(config.url, headers=auth(eva)).status_code == read
    assert config.put(eva, description="Cizí popis.").status_code == write
    assert config.restore(eva).status_code == write
    assert config.get() == before


# --- databáze ---------------------------------------------------------------------------


def test_one_config_per_project(db_session: Session, project: Project) -> None:
    db_session.add_all([ProjectConfig(project_id=project.id, description="x") for _ in range(2)])

    with pytest.raises(IntegrityError, match="uq_project_configs_project_id"):
        db_session.flush()


def test_config_is_deleted_with_project(config: Config, db_session: Session) -> None:
    config.analyse()

    assert config.api.delete(config.project_url, headers=auth(config.user)).status_code == 204
    assert db_session.scalars(select(ProjectConfig)).all() == []
    assert len(db_session.scalars(select(Analysis)).all()) == 1


def test_project_deleted_while_result_is_saved(
    db_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Mazání projektu a uložení výsledku ve stejnou chvíli nesmí skončit uváznutím."""
    sessions = sessionmaker(bind=db_engine, expire_on_commit=False)
    with sessions() as db:
        project = add_project(db, make_user(db, "soubeh"))
        analysis_id = create_analysis(db, project, project.owner_id).id
    saving, errors = threading.Event(), []

    def slow_store(*args: Any, **kwargs: Any) -> None:
        saving.set()
        time.sleep(0.5)
        store_ai_version(*args, **kwargs)

    monkeypatch.setattr("app.modules.ai.service.store_ai_version", slow_store)

    def remove() -> None:
        saving.wait(5)
        try:
            with sessions() as db:
                db.execute(delete(Project))
                db.commit()
        except Exception as exc:
            errors.append(exc)

    try:
        thread = threading.Thread(target=remove)
        thread.start()
        run_analysis(analysis_id, sessions)
        thread.join(10)

        assert errors == []
        with sessions() as db:
            analysis = db.get(Analysis, analysis_id)
            assert analysis is not None
            assert (analysis.status, analysis.project_id) == ("succeeded", None)
            assert db.scalars(select(ProjectConfig)).all() == []
    finally:
        with sessions() as db:
            db.execute(delete(User))
            db.commit()


def test_migration_0009_upgrade_and_downgrade(empty_database: str) -> None:
    alembic = alembic_config(empty_database)
    engine = create_engine(empty_database)
    try:
        command.upgrade(alembic, "0009")
        columns = {item["name"]: item for item in inspect(engine).get_columns("project_configs")}
        assert columns.keys() == set(ProjectConfig.__table__.columns.keys())
        assert not columns["description"]["nullable"]

        command.downgrade(alembic, "0008")
        tables = inspect(engine).get_table_names()
        assert "project_configs" not in tables
        assert "analyses" in tables

        command.upgrade(alembic, "0009")
        assert "project_configs" in inspect(engine).get_table_names()
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT count(*) FROM project_configs")) == 0
    finally:
        engine.dispose()
