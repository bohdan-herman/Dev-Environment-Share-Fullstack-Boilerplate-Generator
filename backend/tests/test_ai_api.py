"""Testy API analýz (spuštění, stav, historie, limit).

Analýza se v testu nespouští ve vlákně, ale až na pokyn (runner.finish), aby šlo ověřit
i odpovědi během běhu. Vlákna a zámky testuje test_ai_service.py.
"""

import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.errors import AppError
from app.main import create_app
from app.modules.ai.analysis_errors import ERROR_MESSAGES
from app.modules.ai.fake import FAKE_RESULTS
from app.modules.ai.models import Analysis
from app.modules.ai.router import get_analysis_runner
from app.modules.ai.service import (
    MAX_ATTEMPTS_FACTOR,
    MAX_HISTORY,
    create_analysis,
    get_quota,
    lock_key,
    month_bounds,
    run_analysis,
)
from app.modules.projects.models import Project
from app.modules.users.models import User
from tests.test_projects_api import auth, make_user

STATUS_URL = "/api/ai/status"


class ManualRunner:
    """Založí analýzu jako skutečný runner, spočítá ji ale až na pokyn testu."""

    def __init__(self, db: Session) -> None:
        self._db = db
        self._waiting: list[uuid.UUID] = []

    def start(self, db: Session, project: Project, user_id: uuid.UUID) -> Analysis:
        analysis = create_analysis(db, project, user_id)
        self._waiting.append(analysis.id)
        return analysis

    def finish(self) -> None:
        def session() -> Session:
            return Session(
                bind=self._db.connection(),
                join_transaction_mode="create_savepoint",
                expire_on_commit=False,
            )

        while self._waiting:
            run_analysis(self._waiting.pop(), session)


@pytest.fixture(autouse=True)
def fake_ai(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "ai_fake", True)
    monkeypatch.setattr(get_settings(), "ai_max_analyses_per_month", 5)


@pytest.fixture
def runner(db_session: Session) -> ManualRunner:
    return ManualRunner(db_session)


@pytest.fixture
def api(settings: Settings, db_session: Session, runner: ManualRunner) -> Iterator[TestClient]:
    def fresh_db() -> Session:
        # Jako v provozu: každý požadavek čte aktuální data.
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


def add_project(db: Session, owner: User, name: str = "ukazka", **fields: Any) -> Project:
    content = {"path": "requirements.txt", "size": 8, "content": "fastapi\n", "truncated": False}
    values: dict[str, Any] = {
        "file_tree": [{"path": "requirements.txt", "type": "file", "size": 8}],
        "key_files": [content],
        "commit_sha": "a" * 40,
    }
    project = Project(
        owner=owner,
        repo_url=f"https://github.com/jan/{name}",
        repo_owner="jan",
        repo_name=name,
        default_branch="main",
        **(values | fields),
    )
    db.add(project)
    db.commit()
    return project


def add_analysis(db: Session, project: Project, status: str, **fields: Any) -> Analysis:
    now = datetime.now(UTC)
    values: dict[str, Any] = {
        "succeeded": {"result": FAKE_RESULTS["python"], "finished_at": now},
        "failed": {"error_code": "ai_timeout", "finished_at": now},
    }.get(status, {})
    analysis = Analysis(
        project_id=project.id,
        user_id=project.owner_id,
        status=status,
        model="claude-sonnet-5-6",
        prompt_version="1",
        **(values | fields),
    )
    db.add(analysis)
    db.commit()
    return analysis


def url(project: Project, analysis_id: object = None) -> str:
    base = f"/api/projects/{project.id}/analyses"
    return f"{base}/{analysis_id}" if analysis_id else base


def error_code(response: Any) -> str:
    return response.json()["error"]["code"]


# --- spuštění a stav --------------------------------------------------------------------


def test_whole_analysis(api: TestClient, jan: User, project: Project, runner: ManualRunner) -> None:
    started = api.post(url(project), headers=auth(jan))

    assert started.status_code == 202
    body = started.json()
    assert body["status"] == "pending"
    assert body["commit_sha"] == "a" * 40
    assert body["result"] is None
    assert body["error"] is None
    assert body["finished_at"] is None

    runner.finish()
    response = api.get(url(project, body["id"]), headers=auth(jan))

    assert response.status_code == 200
    done = response.json()
    assert done["id"] == body["id"]
    assert done["status"] == "succeeded"
    assert "FastAPI" in done["result"]["description"]
    assert done["result"]["services"][0]["port"] == 8000
    assert done["result"]["input_notes"] == []
    paths = [item["path"] for item in done["result"]["files"]]
    assert paths == ["docker-compose.yml", "Dockerfile", ".env.example"]
    assert done["finished_at"] is not None


def test_unsafe_config_is_not_saved(
    api: TestClient,
    jan: User,
    project: Project,
    runner: ManualRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Popis projektu zůstane, nebezpečné soubory ne."""
    python = FAKE_RESULTS["python"]
    services = [python["services"][0] | {"image": "evil/miner:1"}]
    monkeypatch.setitem(FAKE_RESULTS, "python", python | {"services": services})
    started = api.post(url(project), headers=auth(jan)).json()
    runner.finish()

    done = api.get(url(project, started["id"]), headers=auth(jan)).json()

    assert done["status"] == "succeeded"
    assert "FastAPI" in done["result"]["description"]
    assert done["result"]["files"] == []
    assert done["result"]["warnings"][0] == (
        "Konfigurace neprošla bezpečnostní kontrolou. "
        "Image „evil/miner:1“ není na seznamu povolených."
    )


def test_failed_analysis_explains_reason(
    api: TestClient, db_session: Session, jan: User, runner: ManualRunner
) -> None:
    project = add_project(db_session, jan, "ai-chyba-pretizeni")
    analysis_id = api.post(url(project), headers=auth(jan)).json()["id"]

    runner.finish()

    body = api.get(url(project, analysis_id), headers=auth(jan)).json()
    assert body["status"] == "failed"
    assert body["result"] is None
    assert body["error"] == {
        "code": "ai_overloaded",
        "message": "AI je momentálně přetížená. Zkuste to prosím za chvíli.",
    }


def test_internal_data_are_not_returned(
    api: TestClient, db_session: Session, jan: User, project: Project
) -> None:
    analysis = add_analysis(db_session, project, "succeeded", input_tokens=10)

    body = api.get(url(project, analysis.id), headers=auth(jan)).json()

    assert not {"user_id", "input_tokens", "output_tokens", "prompt_version"} & body.keys()


def test_unknown_error_code_has_general_message(
    api: TestClient, db_session: Session, jan: User, project: Project
) -> None:
    analysis = add_analysis(db_session, project, "failed", error_code="neznama_chyba")

    error = api.get(url(project, analysis.id), headers=auth(jan)).json()["error"]

    assert error == {"code": "neznama_chyba", "message": ERROR_MESSAGES["internal_error"]}


def test_every_ai_error_has_message() -> None:
    """Nová chyba klienta AI nesmí zůstat bez zprávy v přehledu chyb analýzy."""
    from app.modules.ai import client

    codes = {
        item.code
        for item in vars(client).values()
        if isinstance(item, type)
        and issubclass(item, AppError)
        and item.__module__ == client.__name__
        and item is not client.AiOutputError
    }

    assert codes <= ERROR_MESSAGES.keys()
    assert all(ERROR_MESSAGES.values())


def test_history_is_sorted_and_without_results(
    api: TestClient, db_session: Session, jan: User, project: Project
) -> None:
    other = add_project(db_session, jan, "jiny")
    add_analysis(db_session, other, "succeeded")
    now = datetime.now(UTC)
    old = add_analysis(db_session, project, "failed", created_at=now - timedelta(days=2))
    new = add_analysis(db_session, project, "succeeded", created_at=now)

    response = api.get(url(project), headers=auth(jan))

    assert response.status_code == 200
    body = response.json()
    assert [item["id"] for item in body] == [str(new.id), str(old.id)]
    assert body[1]["error"]["code"] == "ai_timeout"
    assert "result" not in body[0]


def test_history_is_limited(
    api: TestClient, db_session: Session, jan: User, project: Project
) -> None:
    for _ in range(MAX_HISTORY + 1):
        add_analysis(db_session, project, "failed")

    assert len(api.get(url(project), headers=auth(jan)).json()) == MAX_HISTORY


def test_project_without_analyses(api: TestClient, jan: User, project: Project) -> None:
    assert api.get(url(project), headers=auth(jan)).json() == []


# --- oprávnění --------------------------------------------------------------------------


def requests(project: Project, analysis_id: object) -> list[tuple[str, str]]:
    return [
        ("POST", url(project)),
        ("GET", url(project)),
        ("GET", url(project, analysis_id)),
    ]


def test_login_is_required(api: TestClient, db_session: Session, project: Project) -> None:
    analysis = add_analysis(db_session, project, "succeeded")

    for method, address in [*requests(project, analysis.id), ("GET", STATUS_URL)]:
        assert api.request(method, address).status_code == 401


@pytest.mark.parametrize(
    ("status", "expected"),
    # Cizí rozpracovaný projekt se tváří jako neexistující.
    [("draft", (404, "project_not_found")), ("published", (403, "not_project_owner"))],
)
def test_foreign_project(
    api: TestClient,
    db_session: Session,
    jan: User,
    eva: User,
    status: str,
    expected: tuple[int, str],
) -> None:
    project = add_project(db_session, jan, status=status)
    analysis = add_analysis(db_session, project, "succeeded")

    for method, address in requests(project, analysis.id):
        response = api.request(method, address, headers=auth(eva))
        assert (response.status_code, error_code(response)) == expected
    assert db_session.scalar(select(func.count()).select_from(Analysis)) == 1


def test_missing_project_and_analysis(
    api: TestClient, db_session: Session, jan: User, project: Project
) -> None:
    other = add_project(db_session, jan, "jiny")
    foreign = add_analysis(db_session, other, "succeeded")

    missing = api.post(f"/api/projects/{uuid.uuid4()}/analyses", headers=auth(jan))
    assert (missing.status_code, error_code(missing)) == (404, "project_not_found")
    # Analýza jiného projektu se přes tento projekt přečíst nedá.
    for analysis_id in (uuid.uuid4(), foreign.id):
        response = api.get(url(project, analysis_id), headers=auth(jan))
        assert (response.status_code, error_code(response)) == (404, "analysis_not_found")


# --- kdy analýza nejde spustit ----------------------------------------------------------


@contextmanager
def computed_elsewhere(engine: Engine, analysis_id: uuid.UUID) -> Iterator[None]:
    """Zámek drží proces, který analýzu počítá (jiné připojení k databázi)."""
    with engine.connect() as worker:
        worker.execute(select(func.pg_advisory_lock(lock_key(analysis_id))))
        try:
            yield
        finally:
            worker.execute(select(func.pg_advisory_unlock(lock_key(analysis_id))))


@pytest.mark.parametrize("read", ["list", "detail"])
def test_crashed_analysis_is_closed_when_page_asks(
    api: TestClient, db_engine: Engine, jan: User, project: Project, read: str
) -> None:
    """Jinak by stránka čekala donekonečna a tlačítko pro novou analýzu by zůstalo zamčené."""
    analysis_id = uuid.UUID(api.post(url(project), headers=auth(jan)).json()["id"])

    def current() -> dict[str, Any]:
        path = url(project) if read == "list" else url(project, analysis_id)
        body = api.get(path, headers=auth(jan)).json()
        return body[0] if read == "list" else body

    with computed_elsewhere(db_engine, analysis_id):
        assert current()["status"] == "pending"

    assert current()["status"] == "failed"
    assert current()["error"]["code"] == "analysis_interrupted"


def test_second_analysis_at_once_is_rejected(
    api: TestClient, db_engine: Engine, jan: User, project: Project
) -> None:
    analysis_id = uuid.UUID(api.post(url(project), headers=auth(jan)).json()["id"])

    with computed_elsewhere(db_engine, analysis_id):
        response = api.post(url(project), headers=auth(jan))

    assert (response.status_code, error_code(response)) == (409, "analysis_already_running")


def test_empty_repository(api: TestClient, db_session: Session, jan: User) -> None:
    project = add_project(db_session, jan, file_tree=[], key_files=[])

    response = api.post(url(project), headers=auth(jan))

    assert (response.status_code, error_code(response)) == (422, "repository_empty")


def test_ai_is_not_configured(
    api: TestClient, jan: User, project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "ai_fake", False)

    response = api.post(url(project), headers=auth(jan))

    assert (response.status_code, error_code(response)) == (503, "ai_not_configured")
    assert api.get(STATUS_URL, headers=auth(jan)).json()["available"] is False
    # Historie je čitelná i s vypnutou AI.
    assert api.get(url(project), headers=auth(jan)).status_code == 200


# --- měsíční limit ----------------------------------------------------------------------


def test_status_shows_quota(
    api: TestClient, db_session: Session, jan: User, eva: User, project: Project
) -> None:
    add_analysis(db_session, project, "succeeded")
    add_analysis(db_session, project, "failed")
    _, end = month_bounds(datetime.now(UTC))

    body = api.get(STATUS_URL, headers=auth(jan)).json()

    assert body["available"] is True
    assert datetime.fromisoformat(body["quota"].pop("resets_at")) == end
    assert body["quota"] == {"used": 1, "limit": 5, "remaining": 4}
    assert api.get(STATUS_URL, headers=auth(eva)).json()["quota"]["used"] == 0


def test_limit_is_reached(
    api: TestClient, db_session: Session, jan: User, project: Project
) -> None:
    for _ in range(5):
        add_analysis(db_session, project, "succeeded")

    response = api.post(url(project), headers=auth(jan))

    assert response.status_code == 429
    error = response.json()["error"]
    assert error["code"] == "analysis_limit_reached"
    assert error["message"] == "Vyčerpali jste měsíční limit analýz (5)."
    assert error["details"]["limit"] == 5
    assert datetime.fromisoformat(error["details"]["resets_at"]) > datetime.now(UTC)


def test_failed_analyses_do_not_count(
    api: TestClient, db_session: Session, jan: User, project: Project
) -> None:
    for status in ["succeeded"] * 4 + ["failed"] * 6:
        add_analysis(db_session, project, status)

    assert api.post(url(project), headers=auth(jan)).status_code == 202


def test_number_of_failed_attempts_is_limited_too(
    api: TestClient, db_session: Session, jan: User, project: Project
) -> None:
    """Odmítnutá odpověď také stojí peníze, nesmí jít opakovat donekonečna."""
    for _ in range(5 * MAX_ATTEMPTS_FACTOR):
        add_analysis(db_session, project, "failed")

    response = api.post(url(project), headers=auth(jan))

    assert (response.status_code, error_code(response)) == (429, "analysis_limit_reached")
    assert "neúspěšných" in response.json()["error"]["message"]
    assert api.get(STATUS_URL, headers=auth(jan)).json()["quota"]["remaining"] == 0


def test_limit_cannot_be_bypassed_by_deleting_project(
    api: TestClient, db_session: Session, jan: User, project: Project
) -> None:
    for _ in range(5):
        add_analysis(db_session, project, "succeeded")
    assert api.delete(f"/api/projects/{project.id}", headers=auth(jan)).status_code == 204

    response = api.post(url(add_project(db_session, jan)), headers=auth(jan))

    assert response.status_code == 429


def test_new_month_resets_limit(db_session: Session, jan: User, project: Project) -> None:
    december = datetime(2026, 12, 31, 23, 59, 59, tzinfo=UTC)
    january = datetime(2027, 1, 1, tzinfo=UTC)
    add_analysis(db_session, project, "succeeded", created_at=december)
    add_analysis(db_session, project, "succeeded", created_at=january)

    assert get_quota(db_session, jan.id, december).used == 1
    assert get_quota(db_session, jan.id, january).used == 1
    assert get_quota(db_session, jan.id, january + timedelta(days=31)).used == 0


@pytest.mark.parametrize(
    ("now", "start", "end"),
    [
        ((2026, 12, 23, 15), (2026, 12, 1), (2027, 1, 1)),
        ((2027, 1, 31, 23), (2027, 1, 1), (2027, 2, 1)),
        ((2028, 2, 29, 0), (2028, 2, 1), (2028, 3, 1)),
    ],
)
def test_month_bounds(now: tuple, start: tuple, end: tuple) -> None:
    assert month_bounds(datetime(*now, tzinfo=UTC)) == (
        datetime(*start, tzinfo=UTC),
        datetime(*end, tzinfo=UTC),
    )


def test_concurrent_requests_do_not_exceed_limit(
    db_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Souběžné analýzy různých projektů téhož uživatele: projde jen tolik, kolik zbývá."""
    monkeypatch.setattr(get_settings(), "ai_max_analyses_per_month", 2)
    sessions = sessionmaker(bind=db_engine, expire_on_commit=False)
    with sessions() as db:
        user = make_user(db, "soubeh")
        projects = [add_project(db, user, f"projekt-{index}") for index in range(5)]
    barrier = threading.Barrier(5)
    outcomes: list[str] = []

    def request(project_id: uuid.UUID) -> None:
        with sessions() as db:
            own_project = db.get(Project, project_id)
            assert own_project is not None
            barrier.wait(5)
            try:
                create_analysis(db, own_project, own_project.owner_id)
                outcomes.append("ok")
            except AppError as exc:
                outcomes.append(exc.code)

    try:
        threads = [threading.Thread(target=request, args=(item.id,)) for item in projects]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(5)

        assert sorted(outcomes) == ["analysis_limit_reached"] * 3 + ["ok"] * 2
    finally:
        with sessions() as db:
            db.execute(delete(User))
            db.commit()


def test_single_runner_for_process() -> None:
    assert get_analysis_runner() is get_analysis_runner()
