"""Testy připojení GitHubu: šifrování tokenu, klient za uživatele, API /api/github."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from urllib.parse import urlparse

import pytest
import respx
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.crypto import decrypt_secret, encrypt_secret
from app.core.database import get_db
from app.core.security import create_access_token
from app.main import create_app
from app.modules.github_account.dependencies import get_user_github_client
from app.modules.github_account.service import github_token
from app.modules.oauth.models import OAuthAccount
from app.modules.oauth.providers import OAuthIdentity
from app.modules.oauth.service import OAuthLoginError, connect_github, login_with_identity
from app.modules.projects.auto_sync import sync_stale_projects
from app.modules.projects.github_client import (
    GitHubClient,
    GitHubTokenRejectedError,
    GitHubUnavailableError,
    create_http_client,
)
from app.modules.projects.models import Project
from app.modules.users.models import User
from tests.test_projects_api import FakeGitHub

APP = "http://localhost:5173"


def github_identity(**values) -> OAuthIdentity:
    data = {
        "provider": "github",
        "provider_user_id": "583231",
        "email": "octo@example.cz",
        "email_verified": True,
        "username_hint": "octocat",
        "access_token": "gho_tajny",
        "scope": "read:user,user:email",
    }
    data.update(values)
    return OAuthIdentity(**data)


def make_user(db: Session, name: str = "jan") -> User:
    user = User(email=f"{name}@example.cz", username=name, password_hash="hash")
    db.add(user)
    db.flush()
    return user


# --- Šifrování ---------------------------------------------------------------------


def test_secret_round_trip_and_ciphertext_differs() -> None:
    encrypted = encrypt_secret("gho_tajny")

    assert "gho_tajny" not in encrypted
    assert decrypt_secret(encrypted) == "gho_tajny"
    assert encrypt_secret("gho_tajny") != encrypted  # náhodný IV


def test_secret_with_other_key_is_unreadable(monkeypatch: pytest.MonkeyPatch) -> None:
    encrypted = encrypt_secret("gho_tajny")
    monkeypatch.setattr(get_settings(), "token_encryption_key", None)
    monkeypatch.setattr(get_settings(), "jwt_secret_key", "jiny-klic-" * 5)

    assert decrypt_secret(encrypted) is None
    assert decrypt_secret(None) is None
    assert decrypt_secret("nesmysl") is None


# --- Klient GitHubu s tokenem uživatele ----------------------------------------------


@pytest.fixture
def api() -> Iterator[respx.MockRouter]:
    with respx.mock(base_url="https://api.github.com", assert_all_called=False) as router:
        yield router


def test_user_token_takes_precedence(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "github_token", "serverovy")

    with create_http_client("uzivatelsky") as http:
        assert http.headers["Authorization"] == "Bearer uzivatelsky"
    with create_http_client() as http:
        assert http.headers["Authorization"] == "Bearer serverovy"


def test_rejected_token(api: respx.MockRouter) -> None:
    api.get("/rate_limit").respond(401, json={"message": "Bad credentials"})

    with create_http_client("zruseny") as http, pytest.raises(GitHubTokenRejectedError) as error:
        GitHubClient(http).get_rate_limit()

    assert error.value.status_code == 409
    assert error.value.code == "github_reconnect_required"


def test_rate_limit(api: respx.MockRouter) -> None:
    api.get("/rate_limit").respond(
        200, json={"resources": {"core": {"limit": 5000, "remaining": 4321, "reset": 1798000000}}}
    )

    with create_http_client("t") as http:
        limit = GitHubClient(http).get_rate_limit()

    assert (limit.limit, limit.remaining) == (5000, 4321)
    assert limit.reset_at == datetime.fromtimestamp(1798000000, tz=UTC)


def test_user_repositories_are_public_only(api: respx.MockRouter) -> None:
    route = api.get("/user/repos").respond(
        200,
        json=[
            {
                "full_name": "octocat/hello",
                "html_url": "https://github.com/octocat/hello",
                "description": "Ahoj",
                "language": "Python",
                "stargazers_count": 3,
                "pushed_at": "2026-11-30T10:00:00Z",
                "fork": False,
                "private": False,
            },
            {"full_name": "octocat/tajny", "html_url": "x", "private": True},
        ],
    )

    with create_http_client("t") as http:
        repos = GitHubClient(http).list_user_repositories()

    assert [repo.full_name for repo in repos] == ["octocat/hello"]
    assert repos[0].stars == 3
    assert route.calls.last.request.url.params["visibility"] == "public"


@pytest.mark.parametrize("body", [{"message": "x"}, [{"full_name": "a"}]])
def test_unexpected_repositories_response(api: respx.MockRouter, body: object) -> None:
    api.get("/user/repos").respond(200, json=body)

    with create_http_client("t") as http, pytest.raises(GitHubUnavailableError):
        GitHubClient(http).list_user_repositories()


# --- Uložení tokenu a připojení ------------------------------------------------------


def test_github_login_stores_encrypted_token(db_session: Session) -> None:
    user, _ = login_with_identity(db_session, github_identity())

    account = db_session.scalars(select(OAuthAccount)).one()
    assert account.access_token_encrypted is not None
    assert "gho_tajny" not in account.access_token_encrypted
    assert account.token_scope == "read:user,user:email"
    assert github_token(db_session, user.id) == "gho_tajny"


def test_google_login_stores_no_token(db_session: Session) -> None:
    login_with_identity(
        db_session, github_identity(provider="google", provider_user_id="1098", access_token="ya")
    )

    assert db_session.scalars(select(OAuthAccount)).one().access_token_encrypted is None


def test_connect_github_to_password_account(db_session: Session) -> None:
    user = make_user(db_session)

    connect_github(db_session, user, github_identity())

    assert github_token(db_session, user.id) == "gho_tajny"
    assert user.password_hash == "hash"


def test_connect_other_github_account_replaces_previous(db_session: Session) -> None:
    user = make_user(db_session)
    connect_github(db_session, user, github_identity())

    connect_github(
        db_session,
        user,
        github_identity(provider_user_id="999", username_hint="jiny", access_token="t2"),
    )

    account = db_session.scalars(select(OAuthAccount)).one()
    assert (account.provider_user_id, account.login) == ("999", "jiny")
    assert github_token(db_session, user.id) == "t2"


def test_github_of_other_user_cannot_be_connected(db_session: Session) -> None:
    login_with_identity(db_session, github_identity())
    eva = make_user(db_session, "eva")

    with pytest.raises(OAuthLoginError) as error:
        connect_github(db_session, eva, github_identity())

    assert error.value.code == "github_linked_elsewhere"


def test_connect_without_token_fails(db_session: Session) -> None:
    with pytest.raises(OAuthLoginError):
        connect_github(db_session, make_user(db_session), github_identity(access_token=None))


# --- Klient za uživatele (dependency) -------------------------------------------------


@pytest.fixture
def fake_github(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "github_fake", True)
    monkeypatch.setattr(get_settings(), "oauth_fake", True)


@pytest.mark.usefixtures("fake_github")
def test_rejected_token_disconnects_github(db_session: Session) -> None:
    user = make_user(db_session)
    connect_github(db_session, user, github_identity())
    dependency = get_user_github_client(user, db_session)
    next(dependency)

    with pytest.raises(GitHubTokenRejectedError):
        dependency.throw(GitHubTokenRejectedError())

    assert github_token(db_session, user.id) is None


# --- API /api/github --------------------------------------------------------------------


@pytest.fixture
def client(settings: Settings, db_session: Session) -> Iterator[TestClient]:
    app = create_app(settings)
    app.dependency_overrides[get_db] = lambda: db_session
    with TestClient(app, base_url=APP, follow_redirects=False) as test_client:
        yield test_client


def auth(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user.id).token}"}


def connect_via_api(client: TestClient, user: User) -> str:
    """Celé připojení: POST /connect → (falešný GitHub) → callback. Vrátí cíl přesměrování."""
    response = client.post("/api/github/connect", json={}, headers=auth(user))
    assert response.status_code == 200
    callback = response.json()["authorize_url"]
    assert callback.startswith(f"{APP}/api/auth/oauth/github/callback?")
    done = client.get(callback.removeprefix(APP))
    assert done.status_code == 302
    return done.headers["location"]


@pytest.mark.usefixtures("fake_github")
def test_status_without_github_shows_shared_limit(client: TestClient, db_session: Session) -> None:
    body = client.get("/api/github/status", headers=auth(make_user(db_session))).json()

    assert body["connected"] is False
    assert body["login"] is None
    assert body["rate_limit"]["limit"] == 5000


@pytest.mark.usefixtures("fake_github")
def test_connect_list_repositories_and_disconnect(client: TestClient, db_session: Session) -> None:
    user = make_user(db_session)

    assert connect_via_api(client, user) == f"{APP}/account?github=connected"

    status = client.get("/api/github/status", headers=auth(user)).json()
    assert status["connected"] is True
    assert status["login"] == "github-uzivatel"
    assert status["connected_at"]

    db_session.add(
        Project(
            owner=user,
            repo_url="https://github.com/e2e-uzivatel/portfolio",
            repo_owner="e2e-uzivatel",
            repo_name="portfolio",
            default_branch="main",
        )
    )
    db_session.flush()
    repos = client.get("/api/github/repos", headers=auth(user)).json()
    assert [repo["full_name"] for repo in repos] == [
        "e2e-uzivatel/todo-api",
        "e2e-uzivatel/portfolio",
        "e2e-uzivatel/chat-server",
    ]
    assert [repo["already_added"] for repo in repos] == [False, True, False]

    assert client.delete("/api/github/connection", headers=auth(user)).status_code == 204
    assert client.get("/api/github/status", headers=auth(user)).json()["connected"] is False
    response = client.get("/api/github/repos", headers=auth(user))
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "github_not_connected"


@pytest.mark.usefixtures("fake_github")
def test_connect_cookie_is_for_connecting_not_login(
    client: TestClient, db_session: Session
) -> None:
    response = client.post(
        "/api/github/connect", json={"next": "/projects/new"}, headers=auth(make_user(db_session))
    )

    from app.modules.oauth.flow import FLOW_COOKIE_NAME, decode_flow

    flow = decode_flow(response.cookies.get(FLOW_COOKIE_NAME))
    assert flow is not None
    assert (flow.mode, flow.next) == ("connect", "/projects/new")


@pytest.mark.usefixtures("fake_github")
def test_github_linked_to_other_user(client: TestClient, db_session: Session) -> None:
    other = make_user(db_session, "eva")
    connect_via_api(client, other)

    location = connect_via_api(client, make_user(db_session, "jan"))

    assert location == f"{APP}/account?github_error=github_linked_elsewhere"


def test_connect_requires_configured_github(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "oauth_fake", False)
    monkeypatch.setattr(get_settings(), "github_oauth_client_id", None)

    response = client.post("/api/github/connect", json={}, headers=auth(make_user(db_session)))

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "github_not_configured"


def test_github_endpoints_require_login(client: TestClient) -> None:
    assert client.get("/api/github/status").status_code == 401
    assert client.post("/api/github/connect", json={}).status_code == 401
    assert client.get("/api/github/repos").status_code == 401


def test_connect_callback_with_unknown_user_fails(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    import uuid

    from app.modules.oauth.flow import FLOW_COOKIE_NAME, encode_flow, new_flow

    monkeypatch.setattr(get_settings(), "oauth_fake", True)
    flow = new_flow("github", None, mode="connect", user_id=str(uuid.uuid4()))
    client.cookies.set(FLOW_COOKIE_NAME, encode_flow(flow), path="/api/auth/oauth")

    response = client.get(
        "/api/auth/oauth/github/callback", params={"code": "falesny-kod", "state": flow.state}
    )

    assert urlparse(response.headers["location"]).query == "github_error=invalid_state"


# --- Automatická aktualizace z limitu autora ----------------------------------------------


def test_auto_sync_uses_client_of_project_owner(db_session: Session) -> None:
    owner = make_user(db_session)
    project = Project(
        owner=owner,
        repo_url="https://github.com/jan/alfa",
        repo_owner="jan",
        repo_name="alfa",
        default_branch="main",
        synced_at=datetime.now(UTC) - timedelta(days=1),
    )
    db_session.add(project)
    db_session.commit()
    github = FakeGitHub()
    github.add("jan", "alfa")
    used_for: list[str] = []

    @contextmanager
    def client_for(item: Project) -> Iterator[FakeGitHub]:
        used_for.append(item.full_name)
        yield github

    report = sync_stale_projects(db_session, client_for, interval=timedelta(hours=6), batch_size=5)

    assert report.checked == 1
    assert used_for == ["jan/alfa"]


def test_auto_sync_disconnects_rejected_owner_token(db_session: Session) -> None:
    owner = make_user(db_session)
    connect_github(db_session, owner, github_identity())
    db_session.add(
        Project(
            owner=owner,
            repo_url="https://github.com/jan/alfa",
            repo_owner="jan",
            repo_name="alfa",
            default_branch="main",
            synced_at=datetime.now(UTC) - timedelta(days=1),
        )
    )
    db_session.commit()

    @contextmanager
    def rejecting(_: Project) -> Iterator[FakeGitHub]:
        raise GitHubTokenRejectedError()
        yield  # pragma: no cover

    report = sync_stale_projects(db_session, rejecting, interval=timedelta(hours=6), batch_size=5)

    assert report.checked == 0
    assert github_token(db_session, owner.id) is None
    assert db_session.scalars(select(Project)).one().sync_error is None


# --- Migrace 0007 --------------------------------------------------------------------------


def test_migration_0007_token_columns(empty_database: str) -> None:
    from alembic import command
    from sqlalchemy import create_engine, inspect

    from tests.conftest import alembic_config

    config = alembic_config(empty_database)
    engine = create_engine(empty_database)
    columns = lambda: {c["name"] for c in inspect(engine).get_columns("oauth_accounts")}  # noqa: E731
    try:
        command.upgrade(config, "0007")
        assert {"access_token_encrypted", "token_scope", "token_updated_at"} <= columns()
        command.downgrade(config, "0006")
        assert "access_token_encrypted" not in columns()
    finally:
        engine.dispose()


def test_fake_login_mode_cannot_connect_real_github(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "oauth_fake", True)
    monkeypatch.setattr(get_settings(), "github_fake", False)

    response = client.post("/api/github/connect", json={}, headers=auth(make_user(db_session)))

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "github_fake_mode"


# --- Častější automatická kontrola s připojeným GitHubem ----------------------------------


def stale_project(db: Session, owner: User, name: str, minutes_ago: float) -> Project:
    project = Project(
        owner=owner,
        repo_url=f"https://github.com/{owner.username}/{name}",
        repo_owner=owner.username,
        repo_name=name,
        default_branch="main",
        synced_at=datetime.now(UTC) - timedelta(minutes=minutes_ago),
    )
    db.add(project)
    db.commit()
    return project


def test_projects_of_connected_owner_are_checked_every_few_minutes(db_session: Session) -> None:
    from app.modules.projects.auto_sync import stale_projects

    connected = make_user(db_session, "jan")
    connect_github(db_session, connected, github_identity())
    plain = make_user(db_session, "eva")
    fast = stale_project(db_session, connected, "rychly", minutes_ago=3)
    slow = stale_project(db_session, plain, "pomaly", minutes_ago=3)
    old = stale_project(db_session, plain, "stary", minutes_ago=7 * 60)
    now = datetime.now(UTC)

    selected = stale_projects(
        db_session, now - timedelta(hours=6), 10, connected_older_than=now - timedelta(minutes=2)
    )

    assert old in selected
    assert fast in selected
    assert slow not in selected


def test_next_check_depends_on_owner_connection(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.modules.projects import schemas

    monkeypatch.setattr(
        schemas,
        "get_settings",
        lambda: Settings(
            _env_file=None,
            environment="development",
            auto_sync_interval_minutes=360,
            auto_sync_connected_interval_minutes=2,
        ),
    )
    connected = make_user(db_session, "jan")
    connect_github(db_session, connected, github_identity())
    plain = make_user(db_session, "eva")
    fast = stale_project(db_session, connected, "rychly", minutes_ago=0)
    slow = stale_project(db_session, plain, "pomaly", minutes_ago=0)

    def next_in_minutes(user: User, project: Project) -> float:
        body = client.get(f"/api/projects/{project.id}", headers=auth(user)).json()
        delta = datetime.fromisoformat(body["next_sync_at"]) - datetime.fromisoformat(
            body["synced_at"]
        )
        assert "fast_sync" not in body
        return delta.total_seconds() / 60

    assert next_in_minutes(connected, fast) == 2
    assert next_in_minutes(plain, slow) == 360


@pytest.mark.parametrize(
    ("interval", "connected", "expected"),
    [(360, 2, 60), (360, 1, 30), (360, 30, 300), (5, 60, 150), (720, 720, 300)],
)
def test_scheduler_wakes_up_often_enough(interval: int, connected: int, expected: int) -> None:
    from app.modules.projects.auto_sync import wake_up_seconds

    settings = Settings(
        _env_file=None,
        auto_sync_interval_minutes=interval,
        auto_sync_connected_interval_minutes=connected,
    )

    assert wake_up_seconds(settings) == expected
