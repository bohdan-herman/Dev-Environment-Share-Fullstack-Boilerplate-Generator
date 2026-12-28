"""Testy životního cyklu analýzy: spuštění na pozadí, souběh, chyby a obnova po restartu.

Analýza běží ve vlastním vlákně s vlastním připojením, proto se data opravdu ukládají do
testovací databáze a po každém testu se smažou.
"""

import threading
import time
import uuid
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete, func, select, text, update
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.errors import AppError, NotFoundError
from app.main import create_app
from app.modules.ai import service
from app.modules.ai.client import AiNotConfiguredError
from app.modules.ai.context import build_context
from app.modules.ai.detection import detect_project
from app.modules.ai.fake import FAKE_MODEL, FAKE_USAGE, FakeClaudeClient
from app.modules.ai.models import Analysis
from app.modules.ai.prompts import PROMPT_VERSION, SYSTEM_PROMPT, build_prompt
from app.modules.ai.result import AnalysisResult
from app.modules.ai.service import (
    AnalysisAlreadyRunningError,
    AnalysisRunner,
    RepositoryEmptyError,
    create_analysis,
    fail_interrupted,
    get_last_result,
    lock_key,
    recover_interrupted_analyses,
    run_analysis,
)
from app.modules.project_config import router as config_router
from app.modules.project_config.models import ProjectConfig
from app.modules.projects.models import Project
from app.modules.users.models import User

TIMEOUT = 5

SessionFactory = sessionmaker[Session]


@pytest.fixture
def sessions(db_engine: Engine) -> Iterator[SessionFactory]:
    factory = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)
    yield factory
    with factory() as db:
        db.execute(delete(User))
        db.commit()


@pytest.fixture
def db(sessions: SessionFactory) -> Iterator[Session]:
    with sessions() as session:
        yield session


@pytest.fixture
def runner(db_engine: Engine, sessions: SessionFactory) -> AnalysisRunner:
    return AnalysisRunner(db_engine, sessions)


@pytest.fixture(autouse=True)
def fake_ai(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "ai_fake", True)


@pytest.fixture
def project(db: Session) -> Project:
    return add_project(db, "ukazka")


def add_project(db: Session, name: str, content: str | None = "fastapi\n") -> Project:
    user = db.scalar(select(User)) or User(
        email="jan@example.cz", username="jan", password_hash="hash"
    )
    files = [] if content is None else [make_file("requirements.txt", content)]
    project = Project(
        owner=user,
        repo_url=f"https://github.com/jan/{name}",
        repo_owner="jan",
        repo_name=name,
        default_branch="main",
        commit_sha="a" * 40,
        file_tree=[{"path": item["path"], "type": "file", "size": 1} for item in files],
        key_files=files,
    )
    db.add(project)
    db.commit()
    return project


def make_file(path: str, content: str | None, **fields: Any) -> dict[str, Any]:
    return {"path": path, "size": 1, "content": content, "truncated": False, "skipped": None} | (
        fields
    )


def create(db: Session, project: Project) -> Analysis:
    return create_analysis(db, project, project.owner_id)


def load(sessions: SessionFactory, analysis_id: uuid.UUID) -> Analysis:
    with sessions() as db:
        analysis = db.get(Analysis, analysis_id)
        assert analysis is not None
        return analysis


def wait_for_threads() -> None:
    for thread in threading.enumerate():
        if thread.name.startswith("analyza-"):
            thread.join(TIMEOUT)
            assert not thread.is_alive(), "Analýza neskončila včas"


def wait_until(condition: Callable[[], bool]) -> None:
    deadline = time.monotonic() + TIMEOUT
    while not condition():
        assert time.monotonic() < deadline, "Podmínka nenastala včas"
        time.sleep(0.01)


def held_locks(engine: Engine) -> int:
    with engine.connect() as connection:
        query = text(
            "SELECT count(*) FROM pg_locks WHERE locktype = 'advisory' "
            "AND database = (SELECT oid FROM pg_database WHERE datname = current_database())"
        )
        return connection.scalar(query) or 0


class SlowAi:
    """AI, která odpoví až na pokyn testu."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.answer = threading.Event()
        self.waiting = 0
        self.most_waiting = 0
        self._guard = threading.Lock()
        outer = self

        class Client(FakeClaudeClient):
            def generate(self, **kwargs: Any) -> Any:
                with outer._guard:
                    outer.waiting += 1
                    outer.most_waiting = max(outer.most_waiting, outer.waiting)
                try:
                    assert outer.answer.wait(TIMEOUT)
                    return super().generate(**kwargs)
                finally:
                    with outer._guard:
                        outer.waiting -= 1

        monkeypatch.setattr(service, "create_ai_client", Client)


@pytest.fixture
def slow_ai(monkeypatch: pytest.MonkeyPatch) -> Iterator[SlowAi]:
    ai = SlowAi(monkeypatch)
    yield ai
    ai.answer.set()
    wait_for_threads()


# --- založení ---------------------------------------------------------------------------


def test_created_analysis_is_pending(db: Session, project: Project) -> None:
    analysis = create(db, project)

    assert analysis.status == "pending"
    assert analysis.project_id == project.id
    assert analysis.user_id == project.owner_id
    assert analysis.commit_sha == "a" * 40
    assert analysis.model == get_settings().ai_model
    assert analysis.prompt_version == PROMPT_VERSION


def test_analysis_is_not_created_without_ai(
    db: Session, project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "ai_fake", False)

    with pytest.raises(AiNotConfiguredError):
        create(db, project)
    assert db.scalar(select(func.count()).select_from(Analysis)) == 0


def test_empty_repository_is_rejected(db: Session) -> None:
    with pytest.raises(RepositoryEmptyError):
        create(db, add_project(db, "prazdny", content=None))


# --- průběh -----------------------------------------------------------------------------


def test_successful_analysis(db: Session, sessions: SessionFactory, project: Project) -> None:
    analysis_id = create(db, project).id

    run_analysis(analysis_id, sessions)

    analysis = load(sessions, analysis_id)
    assert analysis.status == "succeeded"
    assert analysis.error_code is None
    assert analysis.result is not None
    assert "FastAPI" in analysis.result["description"]
    assert analysis.result["input_notes"] == []
    assert analysis.model == FAKE_MODEL
    assert analysis.input_tokens == FAKE_USAGE.input_tokens
    assert analysis.output_tokens == FAKE_USAGE.output_tokens
    assert analysis.started_at is not None and analysis.finished_at is not None
    assert analysis.created_at <= analysis.started_at <= analysis.finished_at


def test_ai_gets_current_prompt_with_hint(
    db: Session, sessions: SessionFactory, project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: dict[str, Any] = {}

    class RecordingAi(FakeClaudeClient):
        def generate(self, **request: Any) -> Any:
            sent.update(request)
            return super().generate(**request)

    monkeypatch.setattr(service, "create_ai_client", RecordingAi)

    run_analysis(create(db, project).id, sessions)

    assert sent["system"] == SYSTEM_PROMPT
    assert sent["prompt"] == build_prompt(build_context(project), detect_project(project))
    assert sent["schema"] is AnalysisResult


def test_result_contains_notes_about_input(
    db: Session, sessions: SessionFactory, project: Project
) -> None:
    project.key_files = [
        make_file("README.md", None, skipped="too_large"),
        make_file(".env.example", "DB_PASSWORD=Tajne42\nAPI_KEY=Tajne43\n"),
    ]
    db.commit()
    analysis_id = create(db, project).id

    run_analysis(analysis_id, sessions)

    result = load(sessions, analysis_id).result
    assert result is not None
    assert result["input_notes"] == [
        "README.md: soubor je příliš velký",
        "počet skrytých tajných hodnot: 2",
    ]


def test_analysis_uses_version_of_project_at_start(
    db: Session, sessions: SessionFactory, project: Project
) -> None:
    analysis_id = create(db, project).id
    project.commit_sha = "b" * 40
    db.commit()

    run_analysis(analysis_id, sessions)

    assert load(sessions, analysis_id).commit_sha == "b" * 40


@pytest.mark.parametrize(
    ("name", "error_code", "input_tokens"),
    [
        ("ai-chyba-timeout", "ai_timeout", 0),
        ("ai-chyba-klic", "ai_key_rejected", 0),
        # Odpověď přišla, jen nejde použít – tokeny se započítají.
        ("ai-chyba-odmitnuti", "ai_refused", FAKE_USAGE.input_tokens),
        ("ai-chyba-neplatne", "ai_invalid_output", FAKE_USAGE.input_tokens),
    ],
)
def test_ai_error_is_stored(
    db: Session, sessions: SessionFactory, name: str, error_code: str, input_tokens: int
) -> None:
    analysis_id = create(db, add_project(db, name)).id

    run_analysis(analysis_id, sessions)

    analysis = load(sessions, analysis_id)
    assert (analysis.status, analysis.error_code) == ("failed", error_code)
    assert analysis.input_tokens == input_tokens
    assert analysis.result is None
    assert analysis.finished_at is not None


def test_unexpected_error_in_the_middle(
    db: Session,
    sessions: SessionFactory,
    project: Project,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def crash(*_: Any, **__: Any) -> None:
        raise RuntimeError("Nečekaný pád")

    monkeypatch.setattr(FakeClaudeClient, "generate", crash)
    analysis_id = create(db, project).id

    run_analysis(analysis_id, sessions)

    analysis = load(sessions, analysis_id)
    assert (analysis.status, analysis.error_code) == ("failed", "internal_error")
    assert "Nečekaný pád" in caplog.text


def test_result_that_database_rejects(
    db: Session, sessions: SessionFactory, project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PostgreSQL neumí uložit znak NUL – analýza nesmí zůstat viset."""
    monkeypatch.setattr(service, "_input_notes", lambda _: ["\x00"])
    analysis_id = create(db, project).id

    run_analysis(analysis_id, sessions)

    assert load(sessions, analysis_id).error_code == "internal_error"


def test_unavailable_database_does_not_crash_thread(caplog: pytest.LogCaptureFixture) -> None:
    def broken() -> Session:
        raise OperationalError("SELECT 1", {}, Exception("spojení odmítnuto"))

    run_analysis(uuid.uuid4(), broken)

    assert "se nepodařilo uložit" in caplog.text


def test_finished_analysis_does_not_run_again(
    db: Session, sessions: SessionFactory, project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    analysis_id = create(db, project).id
    run_analysis(analysis_id, sessions)
    finished_at = load(sessions, analysis_id).finished_at
    monkeypatch.setattr(service, "create_ai_client", lambda: pytest.fail("AI se volá znovu"))

    run_analysis(analysis_id, sessions)

    assert load(sessions, analysis_id).finished_at == finished_at


def test_project_deleted_before_start(
    db: Session, sessions: SessionFactory, project: Project
) -> None:
    analysis_id = create(db, project).id
    db.delete(project)
    db.commit()

    run_analysis(analysis_id, sessions)

    analysis = load(sessions, analysis_id)
    assert (analysis.status, analysis.error_code) == ("failed", "project_deleted")


# --- na pozadí --------------------------------------------------------------------------


def test_analysis_runs_in_background(
    db: Session,
    db_engine: Engine,
    sessions: SessionFactory,
    project: Project,
    runner: AnalysisRunner,
    slow_ai: SlowAi,
) -> None:
    analysis = runner.start(db, project, project.owner_id)

    # Požadavek se vrátil, i když AI ještě neodpověděla.
    assert analysis.status == "pending"
    wait_until(lambda: slow_ai.waiting == 1)
    assert load(sessions, analysis.id).status == "running"
    assert held_locks(db_engine) == 1

    slow_ai.answer.set()
    wait_for_threads()

    assert load(sessions, analysis.id).status == "succeeded"
    assert held_locks(db_engine) == 0


def test_project_deleted_during_analysis(
    db: Session,
    sessions: SessionFactory,
    project: Project,
    runner: AnalysisRunner,
    slow_ai: SlowAi,
) -> None:
    analysis_id = runner.start(db, project, project.owner_id).id
    wait_until(lambda: slow_ai.waiting == 1)
    db.delete(project)
    db.commit()

    slow_ai.answer.set()
    wait_for_threads()

    # Analýza proběhla a stála tokeny, do měsíčního limitu patří.
    analysis = load(sessions, analysis_id)
    assert (analysis.status, analysis.project_id) == ("succeeded", None)


def test_project_deleted_while_analysis_is_created(
    db: Session, sessions: SessionFactory, project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    def delete_project(*_: object) -> None:
        with sessions() as other:
            other.execute(delete(Project))
            other.commit()

    monkeypatch.setattr(service, "check_limit", delete_project)

    with pytest.raises(NotFoundError) as caught:
        create_analysis(db, project, project.owner_id)

    assert caught.value.code == "project_not_found"


def test_config_is_locked_during_restore(
    db: Session, sessions: SessionFactory, project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Analýza, která právě končí, počká – starší výsledek ji nesmí přepsat."""
    run_analysis(create(db, project).id, sessions)
    free = select(ProjectConfig.id).with_for_update(skip_locked=True)

    def last_result(session: Session, project_id: uuid.UUID) -> Analysis | None:
        with sessions() as other:
            assert other.scalar(free) is None
        return get_last_result(session, project_id)

    monkeypatch.setattr(config_router, "get_last_result", last_result)

    config_router.restore_config(project, db)

    with sessions() as other:
        assert other.scalar(free) is not None


def test_account_deleted_during_analysis(
    db: Session, project: Project, runner: AnalysisRunner, slow_ai: SlowAi
) -> None:
    runner.start(db, project, project.owner_id)
    wait_until(lambda: slow_ai.waiting == 1)
    db.execute(delete(User))
    db.commit()

    slow_ai.answer.set()
    wait_for_threads()

    assert db.scalar(select(func.count()).select_from(Analysis)) == 0


def test_second_analysis_of_project_is_rejected(
    db: Session,
    db_engine: Engine,
    project: Project,
    runner: AnalysisRunner,
    slow_ai: SlowAi,
) -> None:
    runner.start(db, project, project.owner_id)

    with pytest.raises(AnalysisAlreadyRunningError):
        runner.start(db, project, project.owner_id)

    # Odmítnutý požadavek po sobě nenechá zámek.
    assert held_locks(db_engine) == 1
    slow_ai.answer.set()
    wait_for_threads()
    runner.start(db, project, project.owner_id)


def test_concurrent_requests_start_only_one_analysis(
    db: Session, sessions: SessionFactory, project: Project, db_engine: Engine, slow_ai: SlowAi
) -> None:
    """Dvojklik nebo dva procesy: projde přesně jeden požadavek a žádný se neoznačí za mrtvý."""
    barrier = threading.Barrier(4)
    outcomes: list[str] = []

    def request() -> None:
        with sessions() as session:
            own_project = session.get(Project, project.id)
            assert own_project is not None
            barrier.wait(TIMEOUT)
            try:
                AnalysisRunner(db_engine, sessions).start(
                    session, own_project, own_project.owner_id
                )
                outcomes.append("ok")
            except AppError as exc:
                outcomes.append(exc.code)

    threads = [threading.Thread(target=request) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(TIMEOUT)

    assert sorted(outcomes) == ["analysis_already_running"] * 3 + ["ok"]
    assert db.scalar(select(func.count()).select_from(Analysis)) == 1


def test_number_of_parallel_analyses_is_limited(
    db: Session, db_engine: Engine, sessions: SessionFactory, slow_ai: SlowAi
) -> None:
    runner = AnalysisRunner(db_engine, sessions, max_parallel=2)
    projects = [add_project(db, f"projekt-{index}") for index in range(4)]
    ids = [runner.start(db, item, item.owner_id).id for item in projects]

    wait_until(lambda: slow_ai.waiting == 2)
    statuses = sorted(load(sessions, analysis_id).status for analysis_id in ids)
    assert statuses == ["pending", "pending", "running", "running"]
    # Čekající analýza má také zámek, takže se nepovažuje za přerušenou.
    assert fail_interrupted(db) == 0

    slow_ai.answer.set()
    wait_for_threads()

    assert {load(sessions, analysis_id).status for analysis_id in ids} == {"succeeded"}
    assert slow_ai.most_waiting == 2


# --- restart serveru --------------------------------------------------------------------


def make_active(db: Session, project: Project, status: str) -> uuid.UUID:
    """Analýza, jejíž proces už neexistuje (nikdo na ni nedrží zámek)."""
    analysis_id = create(db, project).id
    if status == "running":
        db.execute(
            update(Analysis)
            .where(Analysis.id == analysis_id)
            .values(status="running", started_at=func.now())
        )
        db.commit()
    return analysis_id


@pytest.mark.parametrize("status", ["pending", "running"])
def test_interrupted_analysis_is_closed_after_restart(
    db: Session, sessions: SessionFactory, project: Project, status: str
) -> None:
    analysis_id = make_active(db, project, status)

    recover_interrupted_analyses(sessions)

    analysis = load(sessions, analysis_id)
    assert (analysis.status, analysis.error_code) == ("failed", "analysis_interrupted")


def test_restart_does_not_touch_finished_analyses(
    db: Session, sessions: SessionFactory, project: Project
) -> None:
    analysis_id = create(db, project).id
    run_analysis(analysis_id, sessions)

    assert fail_interrupted(db) == 0
    assert load(sessions, analysis_id).status == "succeeded"


def test_analysis_of_another_running_process_is_kept(
    db: Session, sessions: SessionFactory, project: Project, runner: AnalysisRunner, slow_ai: SlowAi
) -> None:
    """Start druhého backendu nesmí ukončit analýzu, kterou počítá první."""
    analysis_id = runner.start(db, project, project.owner_id).id
    wait_until(lambda: slow_ai.waiting == 1)

    recover_interrupted_analyses(sessions)

    assert load(sessions, analysis_id).status == "running"


def test_interrupted_analysis_does_not_block_new_one(
    db: Session, sessions: SessionFactory, project: Project, runner: AnalysisRunner
) -> None:
    old = make_active(db, project, "running")

    new = runner.start(db, project, project.owner_id).id
    wait_for_threads()

    assert load(sessions, old).error_code == "analysis_interrupted"
    assert load(sessions, new).status == "succeeded"


def test_late_answer_does_not_overwrite_closed_analysis(
    db: Session, sessions: SessionFactory, project: Project, runner: AnalysisRunner, slow_ai: SlowAi
) -> None:
    analysis_id = runner.start(db, project, project.owner_id).id
    wait_until(lambda: slow_ai.waiting == 1)
    service._finish(db, analysis_id, error_code="analysis_interrupted")

    slow_ai.answer.set()
    wait_for_threads()

    assert load(sessions, analysis_id).status == "failed"


def test_runner_recovers_from_lost_connection(
    db: Session, db_engine: Engine, runner: AnalysisRunner, slow_ai: SlowAi
) -> None:
    """Po výpadku spojení se zámky získají znovu, i ty pro už běžící analýzy."""
    projects = [add_project(db, name) for name in ("prvni", "druhy")]
    runner.start(db, projects[0], projects[0].owner_id)
    wait_until(lambda: slow_ai.waiting == 1)
    assert runner._connection is not None
    pid = runner._connection.scalar(text("SELECT pg_backend_pid()"))
    db.execute(text("SELECT pg_terminate_backend(:pid)"), {"pid": pid})
    db.commit()
    wait_until(lambda: held_locks(db_engine) == 0)

    runner.start(db, projects[1], projects[1].owner_id)

    assert held_locks(db_engine) == 2
    slow_ai.answer.set()
    wait_for_threads()
    assert held_locks(db_engine) == 0
    assert set(db.scalars(select(Analysis.status))) == {"succeeded"}


def test_unavailable_database_does_not_stop_server_start(
    caplog: pytest.LogCaptureFixture,
) -> None:
    def broken() -> Session:
        raise OperationalError("SELECT 1", {}, Exception("spojení odmítnuto"))

    recover_interrupted_analyses(broken)

    assert "nepodařilo zkontrolovat" in caplog.text


@pytest.mark.parametrize(("environment", "calls"), [("development", 1), ("test", 0)])
def test_recovery_runs_at_server_start(
    monkeypatch: pytest.MonkeyPatch, environment: str, calls: int
) -> None:
    called: list[Any] = []
    monkeypatch.setattr("app.main.recover_interrupted_analyses", called.append)
    settings = Settings(_env_file=None, environment=environment, auto_sync_enabled=False)

    with TestClient(create_app(settings)):
        pass

    assert len(called) == calls


def test_lock_key_fits_into_bigint() -> None:
    for value in (0, 2**128 - 1, 2**127):
        assert -(2**63) <= lock_key(uuid.UUID(int=value)) < 2**63
