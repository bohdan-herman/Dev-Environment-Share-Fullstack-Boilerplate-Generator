"""Testy přihlášení přes OAuth (služba i endpointy /api/auth/oauth)."""

from collections.abc import Iterator
from urllib.parse import parse_qs, urlparse

import pytest
import respx
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.security import hash_password
from app.main import create_app
from app.modules.oauth.flow import FLOW_COOKIE_NAME, code_challenge, decode_flow
from app.modules.oauth.models import OAuthAccount
from app.modules.oauth.providers import OAuthIdentity
from app.modules.oauth.service import (
    OAuthLoginError,
    login_with_identity,
    unique_username,
    username_base,
)
from app.modules.users.models import User

APP = "http://localhost:5173"


def identity(**values) -> OAuthIdentity:
    data = {
        "provider": "github",
        "provider_user_id": "583231",
        "email": "octo@example.cz",
        "email_verified": True,
        "username_hint": "octocat",
    }
    data.update(values)
    return OAuthIdentity(**data)


def add_user(db: Session, email: str, username: str, password: str | None = "Heslo123") -> User:
    user = User(
        email=email,
        username=username,
        password_hash=hash_password(password) if password else None,
    )
    db.add(user)
    db.flush()
    return user


# --- Účet podle identity ------------------------------------------------------------


def test_first_login_creates_user_without_password(db_session: Session) -> None:
    user, refresh_token = login_with_identity(db_session, identity())

    assert (user.email, user.username, user.password_hash) == ("octo@example.cz", "octocat", None)
    account = db_session.scalars(select(OAuthAccount)).one()
    assert (account.provider, account.provider_user_id, account.user_id) == (
        "github",
        "583231",
        user.id,
    )
    assert account.last_login_at is not None
    assert refresh_token


def test_next_login_uses_linked_account_even_with_new_email(db_session: Session) -> None:
    first, _ = login_with_identity(db_session, identity())

    again, _ = login_with_identity(db_session, identity(email="novy@example.cz"))

    assert again.id == first.id
    assert db_session.scalars(select(OAuthAccount)).one().email == "novy@example.cz"


def test_existing_user_with_same_email_is_linked(db_session: Session) -> None:
    existing = add_user(db_session, "octo@example.cz", "jan")

    user, _ = login_with_identity(db_session, identity(email="Octo@Example.cz"))

    assert user.id == existing.id
    assert user.password_hash is not None  # heslo zůstává, jde se přihlásit oběma způsoby


def test_one_user_can_link_github_and_google(db_session: Session) -> None:
    by_github, _ = login_with_identity(db_session, identity())
    by_google, _ = login_with_identity(
        db_session, identity(provider="google", provider_user_id="1098", username_hint="octo")
    )

    assert by_google.id == by_github.id
    assert len(db_session.scalars(select(OAuthAccount)).all()) == 2


@pytest.mark.parametrize("values", [{"email": None}, {"email_verified": False}])
def test_unverified_email_is_rejected(db_session: Session, values: dict) -> None:
    add_user(db_session, "octo@example.cz", "jan")

    with pytest.raises(OAuthLoginError) as error:
        login_with_identity(db_session, identity(**values))

    assert error.value.code == "email_unverified"
    assert db_session.scalars(select(OAuthAccount)).all() == []


def test_disabled_account_cannot_log_in(db_session: Session) -> None:
    user = add_user(db_session, "octo@example.cz", "jan")
    user.is_active = False
    db_session.commit()

    with pytest.raises(OAuthLoginError) as error:
        login_with_identity(db_session, identity())

    assert error.value.code == "account_disabled"


@pytest.mark.parametrize(
    ("hint", "expected"),
    [
        ("octocat", "octocat"),
        ("Jiří Novák", "Jiri-Novak"),
        ("ab", "uzivatel"),
        (None, "uzivatel"),
        ("x" * 50, "x" * 26),
        ("..jan..", "jan"),
    ],
)
def test_username_from_hint(hint: str | None, expected: str) -> None:
    assert username_base(hint) == expected


def test_taken_username_gets_number(db_session: Session) -> None:
    add_user(db_session, "a@example.cz", "octocat")
    add_user(db_session, "b@example.cz", "Octocat2")

    assert unique_username(db_session, "octocat") == "octocat3"


# --- Endpointy ---------------------------------------------------------------------


@pytest.fixture
def api(settings: Settings, db_session: Session) -> Iterator[TestClient]:
    app = create_app(settings)
    app.dependency_overrides[get_db] = lambda: db_session
    with TestClient(app, base_url=APP, follow_redirects=False) as client:
        yield client


@pytest.fixture
def fake_oauth(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "oauth_fake", True)


@pytest.fixture
def github_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "oauth_fake", False)
    monkeypatch.setattr(get_settings(), "github_oauth_client_id", "klient-id")
    monkeypatch.setattr(get_settings(), "github_oauth_client_secret", "klient-tajemstvi")
    monkeypatch.setattr(get_settings(), "google_oauth_client_id", None)


def location(response) -> str:
    assert response.status_code == 302, response.text
    return response.headers["location"]


def test_providers_without_keys(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("github", "google"):
        monkeypatch.setattr(get_settings(), f"{name}_oauth_client_id", None)
    monkeypatch.setattr(get_settings(), "oauth_fake", False)

    assert api.get("/api/auth/oauth/providers").json() == []


@pytest.mark.usefixtures("github_keys")
def test_providers_with_keys(api: TestClient) -> None:
    assert api.get("/api/auth/oauth/providers").json() == [{"id": "github", "name": "GitHub"}]


@pytest.mark.usefixtures("github_keys")
def test_unconfigured_provider_returns_to_login(api: TestClient) -> None:
    assert location(api.get("/api/auth/oauth/google/start")) == (
        f"{APP}/login?oauth_error=not_configured"
    )


@pytest.mark.usefixtures("github_keys")
def test_start_redirects_to_github_with_state_and_pkce(api: TestClient) -> None:
    response = api.get("/api/auth/oauth/github/start", params={"next": "/projects/abc"})

    url = location(response)
    params = {key: value[0] for key, value in parse_qs(urlparse(url).query).items()}
    assert url.startswith("https://github.com/login/oauth/authorize?")
    assert params["redirect_uri"] == f"{APP}/api/auth/oauth/github/callback"

    cookie = response.cookies.get(FLOW_COOKIE_NAME)
    flow = decode_flow(cookie)
    assert flow is not None
    assert params["state"] == flow.state
    assert params["code_challenge"] == code_challenge(flow.code_verifier)
    assert flow.next == "/projects/abc"
    header = response.headers["set-cookie"].lower()
    assert "httponly" in header
    assert "path=/api/auth/oauth" in header
    assert "samesite=lax" in header


@pytest.mark.usefixtures("github_keys")
def test_full_github_login(api: TestClient) -> None:
    start = api.get("/api/auth/oauth/github/start", params={"next": "/projects"})
    state = parse_qs(urlparse(location(start)).query)["state"][0]

    with respx.mock(assert_all_called=False) as github:
        token = github.post("https://github.com/login/oauth/access_token").respond(
            200, json={"access_token": "gho_token"}
        )
        github.get("https://api.github.com/user").respond(200, json={"id": 1, "login": "octocat"})
        github.get("https://api.github.com/user/emails").respond(
            200, json=[{"email": "octo@example.cz", "primary": True, "verified": True}]
        )
        response = api.get(
            "/api/auth/oauth/github/callback", params={"code": "kod", "state": state}
        )

    assert location(response) == f"{APP}/projects"
    flow = decode_flow(start.cookies.get(FLOW_COOKIE_NAME))
    assert flow is not None
    sent = parse_qs(token.calls.last.request.content.decode())
    assert sent["code_verifier"] == [flow.code_verifier]
    # Přihlášení je stejné jako po zadání hesla: refresh token v cookie.
    refreshed = api.post("/api/auth/refresh")
    assert refreshed.status_code == 200
    me = api.get(
        "/api/auth/me", headers={"Authorization": f"Bearer {refreshed.json()['access_token']}"}
    )
    assert me.json()["username"] == "octocat"


@pytest.mark.usefixtures("fake_oauth")
def test_fake_login_round_trip(api: TestClient) -> None:
    start = api.get("/api/auth/oauth/google/start", params={"next": "/projects/1"})
    callback = location(start)
    assert callback.startswith(f"{APP}/api/auth/oauth/google/callback?")

    response = api.get(callback.removeprefix(APP))

    assert location(response) == f"{APP}/projects/1"
    assert api.post("/api/auth/refresh").status_code == 200


@pytest.mark.usefixtures("fake_oauth")
def test_open_redirect_is_blocked(api: TestClient) -> None:
    start = api.get("/api/auth/oauth/github/start", params={"next": "https://zly-web.cz"})

    assert location(api.get(location(start).removeprefix(APP))) == f"{APP}/projects"


@pytest.mark.usefixtures("fake_oauth")
def test_callback_without_flow_cookie_is_rejected(api: TestClient) -> None:
    response = api.get("/api/auth/oauth/github/callback", params={"code": "x", "state": "s"})

    assert location(response) == f"{APP}/login?oauth_error=invalid_state"


@pytest.mark.usefixtures("fake_oauth")
def test_callback_with_other_state_is_rejected(api: TestClient) -> None:
    start = api.get("/api/auth/oauth/github/start")
    params = parse_qs(urlparse(location(start)).query)

    response = api.get(
        "/api/auth/oauth/github/callback", params={"code": params["code"][0], "state": "podvrh"}
    )

    assert location(response) == f"{APP}/login?oauth_error=invalid_state"
    assert api.post("/api/auth/refresh").status_code == 401


@pytest.mark.usefixtures("fake_oauth")
def test_flow_of_other_provider_is_rejected(api: TestClient) -> None:
    start = api.get("/api/auth/oauth/github/start")
    params = parse_qs(urlparse(location(start)).query)

    response = api.get(
        "/api/auth/oauth/google/callback",
        params={"code": params["code"][0], "state": params["state"][0]},
    )

    assert location(response) == f"{APP}/login?oauth_error=invalid_state"


@pytest.mark.parametrize(
    ("error", "code"), [("access_denied", "cancelled"), ("server_error", "provider_error")]
)
@pytest.mark.usefixtures("fake_oauth")
def test_provider_error_returns_to_login(api: TestClient, error: str, code: str) -> None:
    response = api.get("/api/auth/oauth/github/callback", params={"error": error})

    assert location(response) == f"{APP}/login?oauth_error={code}"


@pytest.mark.usefixtures("github_keys")
def test_rejected_code_returns_to_login(api: TestClient) -> None:
    start = api.get("/api/auth/oauth/github/start")
    state = parse_qs(urlparse(location(start)).query)["state"][0]

    with respx.mock(assert_all_called=False) as github:
        github.post("https://github.com/login/oauth/access_token").respond(
            200, json={"error": "bad_verification_code"}
        )
        response = api.get(
            "/api/auth/oauth/github/callback", params={"code": "stary", "state": state}
        )

    assert location(response) == f"{APP}/login?oauth_error=provider_error"


@pytest.mark.usefixtures("fake_oauth")
def test_user_without_password_cannot_use_password_login(
    api: TestClient, db_session: Session
) -> None:
    start = api.get("/api/auth/oauth/github/start")
    api.get(location(start).removeprefix(APP))
    api.post("/api/auth/logout")

    response = api.post(
        "/api/auth/login", json={"email": "github.uzivatel@example.cz", "password": "Heslo123"}
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_credentials"


# --- Migrace 0006 ------------------------------------------------------------------


def test_migration_0006_allows_users_without_password(empty_database: str) -> None:
    import uuid

    from alembic import command
    from sqlalchemy import create_engine, inspect, text

    from tests.conftest import alembic_config

    config = alembic_config(empty_database)
    engine = create_engine(empty_database)
    try:
        command.upgrade(config, "0006")
        assert "oauth_accounts" in inspect(engine).get_table_names()
        with engine.begin() as conn:
            conn.execute(
                text("INSERT INTO users (id, email, username) VALUES (:id, 'a@b.cz', 'oauth')"),
                {"id": uuid.uuid4()},
            )

        command.downgrade(config, "0005")

        assert "oauth_accounts" not in inspect(engine).get_table_names()
        with engine.connect() as conn:
            assert conn.scalar(text("SELECT password_hash FROM users")) == "!"
    finally:
        engine.dispose()
