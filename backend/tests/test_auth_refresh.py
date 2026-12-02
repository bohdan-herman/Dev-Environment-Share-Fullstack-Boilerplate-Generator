"""Testy refresh tokenů: vydání při přihlášení, rotace, odhlášení a bezpečnost cookie."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from pydantic import ValidationError
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import decode_access_token, hash_password
from app.modules.auth.models import RefreshToken
from app.modules.auth.refresh_tokens import hash_token
from app.modules.users.models import User

COOKIE = "refresh_token"
CREDENTIALS = {"email": "jan@example.cz", "password": "Heslo123"}


@pytest.fixture
def user(db_session: Session) -> User:
    user = User(email="jan@example.cz", username="jan", password_hash=hash_password("Heslo123"))
    db_session.add(user)
    db_session.flush()
    return user


def login(client: TestClient) -> str:
    """Přihlásí uživatele a vrátí refresh token z cookie."""
    response = client.post("/api/auth/login", json=CREDENTIALS)
    assert response.status_code == 200
    return response.cookies[COOKIE]


def post_with_token(client: TestClient, path: str, token: str | None) -> Response:
    """Pošle požadavek s konkrétním refresh tokenem (bez cookies uložených v klientovi)."""
    client.cookies.clear()
    headers = {"Cookie": f"{COOKIE}={token}"} if token else {}
    return client.post(f"/api/auth/{path}", headers=headers)


def set_cookie_header(response: Response) -> str:
    return "; ".join(response.headers.get_list("set-cookie"))


# --- Přihlášení ----------------------------------------------------------------


def test_login_sets_secure_refresh_cookie(client: TestClient, user: User) -> None:
    response = client.post("/api/auth/login", json=CREDENTIALS)

    header = set_cookie_header(response)
    assert f"{COOKIE}=" in header
    assert "HttpOnly" in header
    assert "Path=/api/auth" in header
    assert "SameSite=lax" in header
    assert "Max-Age=1209600" in header  # 14 dní


def test_refresh_token_is_not_in_response_body(client: TestClient, user: User) -> None:
    response = client.post("/api/auth/login", json=CREDENTIALS)

    assert response.cookies[COOKIE] not in response.text
    assert "refresh" not in response.json()


def test_only_hash_of_refresh_token_is_stored(
    client: TestClient, user: User, db_session: Session
) -> None:
    raw_token = login(client)

    record = db_session.scalars(select(RefreshToken)).one()
    assert record.token_hash == hash_token(raw_token)
    assert record.token_hash != raw_token
    assert record.user_id == user.id
    assert record.revoked_at is None


# --- Obnovení (rotace) -------------------------------------------------------


def test_refresh_returns_new_access_token(client: TestClient, user: User) -> None:
    raw_token = login(client)

    response = post_with_token(client, "refresh", raw_token)

    assert response.status_code == 200
    assert decode_access_token(response.json()["access_token"]) == user.id


def test_refresh_rotates_token(client: TestClient, user: User) -> None:
    old_token = login(client)

    response = post_with_token(client, "refresh", old_token)

    new_token = response.cookies[COOKIE]
    assert new_token != old_token
    assert post_with_token(client, "refresh", new_token).status_code == 200


def test_old_token_does_not_work_after_rotation(client: TestClient, user: User) -> None:
    old_token = login(client)
    post_with_token(client, "refresh", old_token)

    response = post_with_token(client, "refresh", old_token)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_refresh_token"


def test_reuse_of_rotated_token_revokes_all_tokens(client: TestClient, user: User) -> None:
    """Použití už vyměněného tokenu = podezření na krádež, odhlásí se všechna zařízení."""
    stolen_token = login(client)
    legit_token = post_with_token(client, "refresh", stolen_token).cookies[COOKIE]
    other_device = login(client)

    post_with_token(client, "refresh", stolen_token)

    assert post_with_token(client, "refresh", legit_token).status_code == 401
    assert post_with_token(client, "refresh", other_device).status_code == 401


def test_rotated_token_points_to_successor(
    client: TestClient, user: User, db_session: Session
) -> None:
    old_token = login(client)
    new_token = post_with_token(client, "refresh", old_token).cookies[COOKIE]

    old = db_session.scalar(select(RefreshToken).filter_by(token_hash=hash_token(old_token)))
    new = db_session.scalar(select(RefreshToken).filter_by(token_hash=hash_token(new_token)))
    assert old.revoked_at is not None
    assert old.replaced_by_id == new.id


# --- Neplatné tokeny ---------------------------------------------------------


@pytest.mark.parametrize("token", [None, "", "neexistujici-token"])
def test_missing_or_unknown_token_returns_401(
    client: TestClient, user: User, token: str | None
) -> None:
    response = post_with_token(client, "refresh", token)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_refresh_token"


def test_expired_token_returns_401(client: TestClient, user: User, db_session: Session) -> None:
    raw_token = login(client)
    record = db_session.scalars(select(RefreshToken)).one()
    record.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db_session.flush()

    assert post_with_token(client, "refresh", raw_token).status_code == 401


def test_disabled_user_cannot_refresh(client: TestClient, user: User, db_session: Session) -> None:
    raw_token = login(client)
    user.is_active = False
    db_session.flush()

    assert post_with_token(client, "refresh", raw_token).status_code == 401


# --- Odhlášení ---------------------------------------------------------------


def test_logout_revokes_token_and_clears_cookie(client: TestClient, user: User) -> None:
    raw_token = login(client)

    response = post_with_token(client, "logout", raw_token)

    assert response.status_code == 204
    header = set_cookie_header(response)
    assert f"{COOKIE}=" in header
    assert "Max-Age=0" in header
    assert post_with_token(client, "refresh", raw_token).status_code == 401


def test_logout_only_affects_current_device(client: TestClient, user: User) -> None:
    first_device = login(client)
    second_device = login(client)

    post_with_token(client, "logout", first_device)

    assert post_with_token(client, "refresh", second_device).status_code == 200


@pytest.mark.parametrize("token", [None, "neexistujici-token"])
def test_logout_without_valid_token_succeeds(client: TestClient, token: str | None) -> None:
    assert post_with_token(client, "logout", token).status_code == 204


def test_logout_twice_succeeds(client: TestClient, user: User) -> None:
    raw_token = login(client)

    assert post_with_token(client, "logout", raw_token).status_code == 204
    assert post_with_token(client, "logout", raw_token).status_code == 204


def test_cookie_flow_like_browser(client: TestClient, user: User) -> None:
    """Prohlížeč posílá cookie automaticky – klient ji uloží a pošle sám."""
    client.post("/api/auth/login", json=CREDENTIALS)

    assert client.post("/api/auth/refresh").status_code == 200
    assert client.post("/api/auth/logout").status_code == 204
    assert client.post("/api/auth/refresh").status_code == 401


# --- Databáze a konfigurace ----------------------------------------------------


def test_deleting_user_deletes_refresh_tokens(
    client: TestClient, user: User, db_session: Session
) -> None:
    login(client)

    db_session.execute(text("DELETE FROM users WHERE id = :id"), {"id": user.id})
    db_session.expunge_all()

    assert db_session.scalar(text("SELECT count(*) FROM refresh_tokens")) == 0


def test_production_requires_secure_cookie() -> None:
    with pytest.raises(ValidationError, match="REFRESH_COOKIE_SECURE"):
        Settings(_env_file=None, environment="production", jwt_secret_key="x" * 48)


def test_samesite_none_requires_secure_cookie() -> None:
    with pytest.raises(ValidationError, match="SAMESITE=none"):
        Settings(_env_file=None, refresh_cookie_samesite="none", refresh_cookie_secure=False)

    settings = Settings(_env_file=None, refresh_cookie_samesite="none", refresh_cookie_secure=True)
    assert settings.refresh_cookie_samesite == "none"
