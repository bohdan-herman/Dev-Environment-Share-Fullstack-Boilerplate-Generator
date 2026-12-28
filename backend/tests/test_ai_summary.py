"""Testy generování popisu: od přidání projektu přes analýzu až po detail projektu."""

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, update
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.main import create_app
from app.modules.ai.fake import FAKE_RESULTS
from app.modules.ai.router import get_analysis_runner
from app.modules.github_account.dependencies import get_user_github_client
from app.modules.project_config.models import ProjectConfig
from app.modules.projects.github_fake import FakeGitHubClient
from app.modules.projects.models import Project
from app.modules.users.models import User
from tests.test_ai_api import ManualRunner, add_analysis, add_project, computed_elsewhere
from tests.test_project_config import make_older
from tests.test_projects_api import auth, make_user

SUMMARY_FIELDS = {
    "project_type",
    "description",
    "technologies",
    "commit_sha",
    "created_at",
    "is_outdated",
    "newer_analysis",
}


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
    app.dependency_overrides[get_user_github_client] = FakeGitHubClient
    with TestClient(app) as client:
        yield client


@pytest.fixture
def jan(db_session: Session) -> User:
    return make_user(db_session, "jan")


def create(api: TestClient, user: User, name: str = "ukazka") -> dict[str, Any]:
    data = {"repo_url": f"https://github.com/jan/{name}"}
    response = api.post("/api/projects", json=data, headers=auth(user))
    assert response.status_code == 201
    return response.json()


def detail(api: TestClient, project_id: object, user: User) -> Any:
    return api.get(f"/api/projects/{project_id}", headers=auth(user))


def analyse(api: TestClient, runner: ManualRunner, project_id: object, user: User) -> dict:
    url = f"/api/projects/{project_id}/analyses"
    started = api.post(url, headers=auth(user))
    assert started.status_code == 202
    runner.finish()
    return api.get(f"{url}/{started.json()['id']}", headers=auth(user)).json()


def test_description_from_repository_to_project_detail(
    api: TestClient, runner: ManualRunner, jan: User
) -> None:
    project = create(api, jan)
    assert project["ai_summary"] is None

    analysis = analyse(api, runner, project["id"], jan)

    assert analysis["status"] == "succeeded"
    # Falešná AI odpověděla v souladu se soubory, server nemá co vytknout.
    assert analysis["result"]["warnings"] == FAKE_RESULTS["python"]["warnings"]
    assert analysis["result"]["confidence"] == "high"
    summary = detail(api, project["id"], jan).json()["ai_summary"]
    assert summary == {
        "project_type": "python",
        "description": FAKE_RESULTS["python"]["description"],
        "technologies": FAKE_RESULTS["python"]["technologies"],
        "commit_sha": project["commit_sha"],
        "created_at": analysis["finished_at"],
        "is_outdated": False,
        "newer_analysis": None,
    }


def test_disagreement_with_files_is_stored(
    api: TestClient, runner: ManualRunner, jan: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    [service] = FAKE_RESULTS["python"]["services"]
    wrong = FAKE_RESULTS["python"] | {"services": [service | {"path": "server"}]}
    monkeypatch.setitem(FAKE_RESULTS, "python", wrong)

    analysis = analyse(api, runner, create(api, jan)["id"], jan)

    assert analysis["status"] == "succeeded"
    assert "Složka server v repozitáři není" in analysis["result"]["warnings"][0]
    assert analysis["result"]["confidence"] == "low"


def test_failed_analysis_has_no_summary(api: TestClient, runner: ManualRunner, jan: User) -> None:
    project = create(api, jan, "ai-chyba-limit")

    assert analyse(api, runner, project["id"], jan)["status"] == "failed"
    assert detail(api, project["id"], jan).json()["ai_summary"] is None


def test_last_successful_result_is_shown(api: TestClient, db_session: Session, jan: User) -> None:
    project = add_project(db_session, jan)
    other = add_project(db_session, jan, "jiny")
    now = datetime.now(UTC)
    for days, name in ((3, "nodejs"), (2, "react")):
        created = now - timedelta(days=days)
        add_analysis(
            db_session, project, "succeeded", result=FAKE_RESULTS[name], created_at=created
        )
    add_analysis(db_session, other, "succeeded")
    # Novější neúspěšná ani běžící analýza hotový popis neskryjí.
    add_analysis(db_session, project, "failed", created_at=now - timedelta(days=1))
    add_analysis(db_session, project, "running")

    summary = detail(api, project.id, jan).json()["ai_summary"]

    assert summary["project_type"] == "react"


def test_summary_is_outdated_after_switching_branch(
    api: TestClient, runner: ManualRunner, jan: User
) -> None:
    project = create(api, jan)
    analyse(api, runner, project["id"], jan)

    def switch(branch: str) -> dict[str, Any]:
        url = f"/api/projects/{project['id']}/sync"
        return api.post(url, json={"branch": branch}, headers=auth(jan)).json()["project"]

    updated = switch("vyvoj")
    assert updated["commit_sha"] != project["commit_sha"]
    # Popis zůstává, jen je označený jako starší.
    assert updated["ai_summary"]["commit_sha"] == project["commit_sha"]
    assert updated["ai_summary"]["is_outdated"] is True
    # Nová analýza se sama nespustí.
    analyses = api.get(f"/api/projects/{project['id']}/analyses", headers=auth(jan)).json()
    assert len(analyses) == 1

    # Po návratu na původní větev konfigurace zase odpovídá kódu.
    assert switch("main")["ai_summary"]["is_outdated"] is False


def test_summary_of_draft_is_hidden_from_others(
    api: TestClient, db_session: Session, jan: User
) -> None:
    project = add_project(db_session, jan)
    add_analysis(db_session, project, "succeeded")

    response = detail(api, project.id, make_user(db_session, "eva"))

    assert response.status_code == 404
    assert FAKE_RESULTS["python"]["description"] not in response.text


def test_others_see_only_summary_of_published_project(
    api: TestClient, db_session: Session, jan: User
) -> None:
    eva = make_user(db_session, "eva")
    project = add_project(db_session, jan, status="published")
    add_analysis(db_session, project, "succeeded")

    response = detail(api, project.id, eva)

    assert response.status_code == 200
    assert response.json()["ai_summary"].keys() == SUMMARY_FIELDS
    analyses = api.get(f"/api/projects/{project.id}/analyses", headers=auth(eva))
    assert analyses.status_code == 403


# --- stav v seznamu projektů --------------------------------------------------------------


def states(api: TestClient, user: User) -> dict[str, str]:
    items = api.get("/api/projects/mine", headers=auth(user)).json()
    assert all("ai_summary" not in item for item in items)
    return {item["repo_name"]: item["ai_state"] for item in items}


def test_state_in_list_follows_analysis(
    api: TestClient, runner: ManualRunner, db_engine: Engine, jan: User
) -> None:
    project_id = create(api, jan)["id"]
    create(api, jan, "druhy")
    assert states(api, jan) == {"ukazka": "none", "druhy": "none"}

    started = api.post(f"/api/projects/{project_id}/analyses", headers=auth(jan)).json()
    with computed_elsewhere(db_engine, uuid.UUID(started["id"])):
        assert states(api, jan) == {"ukazka": "running", "druhy": "none"}

    runner.finish()
    assert states(api, jan) == {"ukazka": "ready", "druhy": "none"}

    data = {"branch": "vyvoj"}
    api.post(f"/api/projects/{project_id}/sync", json=data, headers=auth(jan))
    assert states(api, jan) == {"ukazka": "outdated", "druhy": "none"}


def test_crashed_analysis_does_not_run_in_list_forever(
    api: TestClient, db_session: Session, jan: User
) -> None:
    project = create(api, jan)
    add_analysis(db_session, db_session.get(Project, uuid.UUID(project["id"])), "running")

    assert states(api, jan) == {"ukazka": "failed"}


def test_failed_state_only_without_config(
    api: TestClient, runner: ManualRunner, db_engine: Engine, db_session: Session, jan: User
) -> None:
    ready = create(api, jan)
    analyse(api, runner, ready["id"], jan)
    failed = create(api, jan, "ai-chyba-vypadek")
    api.post(f"/api/projects/{failed['id']}/analyses", headers=auth(jan))
    runner.finish()
    assert states(api, jan) == {"ukazka": "ready", "ai-chyba-vypadek": "failed"}

    # Neúspěch po úspěchu: konfigurace platí dál. Nová analýza po neúspěchu: zase běží.
    make_older(db_session)
    add_analysis(db_session, db_session.get(Project, uuid.UUID(ready["id"])), "failed")
    again = add_analysis(db_session, db_session.get(Project, uuid.UUID(failed["id"])), "running")
    with computed_elsewhere(db_engine, again.id):
        assert states(api, jan) == {"ukazka": "ready", "ai-chyba-vypadek": "running"}


@pytest.mark.parametrize("change", [{"files": []}, {"commit_sha": None}])
def test_project_with_description_only(
    api: TestClient,
    runner: ManualRunner,
    db_session: Session,
    jan: User,
    change: dict[str, Any],
) -> None:
    analyse(api, runner, create(api, jan)["id"], jan)
    db_session.execute(update(ProjectConfig).values(**change))
    db_session.commit()

    assert states(api, jan) == {"ukazka": "not_runnable"}


def test_empty_project_list(api: TestClient, jan: User) -> None:
    assert states(api, jan) == {}
