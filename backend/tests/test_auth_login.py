"""Testy přihlášení (POST /api/auth/login) a vydávání access tokenů."""

import uuid
from datetime import UTC, datetime

import jwt
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.config import DEV_JWT_SECRET, Settings, get_settings
from app.core.security import create_access_token, hash_password
from app.modules.users.models import User

URL = "/api/auth/login"


@pytest.fixture
def user(db_session: Session) -> User:
    user = User(email="jan@example.cz", username="jan", password_hash=hash_password("Heslo123"))
    db_session.add(user)
    db_session.flush()
    return user


def decode(token: str) -> dict:
    settings = get_settings()
    return jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])


# --- Úspěšné přihlášení ----------------------------------------------------


def test_login_returns_access_token(client: TestClient, user: User) -> None:
    response = client.post(URL, json={"email": "jan@example.cz", "password": "Heslo123"})

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 15 * 60
    claims = decode(body["access_token"])
    assert claims["sub"] == str(user.id)
    assert claims["type"] == "access"


@pytest.mark.parametrize("email", ["JAN@example.cz", "  jan@example.cz  ", "Jan@Example.CZ"])
def test_email_is_case_insensitive(client: TestClient, user: User, email: str) -> None:
    response = client.post(URL, json={"email": email, "password": "Heslo123"})

    assert response.status_code == 200


def test_each_login_gets_unique_token(client: TestClient, user: User) -> None:
    data = {"email": "jan@example.cz", "password": "Heslo123"}

    first = client.post(URL, json=data).json()["access_token"]
    second = client.post(URL, json=data).json()["access_token"]

    assert first != second


# --- Neúspěšné přihlášení --------------------------------------------------


@pytest.mark.parametrize(
    ("email", "password"),
    [
        ("jan@example.cz", "Spatne123"),
        ("jan@example.cz", "heslo123"),
        ("nikdo@example.cz", "Heslo123"),
        ("neni-email", "Heslo123"),
    ],
    ids=["spatne-heslo", "jina-velikost-hesla", "neexistujici-email", "neplatny-email"],
)
def test_wrong_credentials_return_same_401(
    client: TestClient, user: User, email: str, password: str
) -> None:
    response = client.post(URL, json={"email": email, "password": password})

    assert response.status_code == 401
    # Stejná odpověď pro všechny případy – nejde zjistit, zda e-mail existuje.
    assert response.json() == {
        "error": {
            "code": "invalid_credentials",
            "message": "Nesprávný e-mail nebo heslo.",
            "details": None,
        }
    }


def test_disabled_account_returns_403(client: TestClient, user: User, db_session: Session) -> None:
    user.is_active = False
    db_session.flush()

    response = client.post(URL, json={"email": "jan@example.cz", "password": "Heslo123"})

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "account_disabled"


def test_disabled_account_with_wrong_password_returns_401(
    client: TestClient, user: User, db_session: Session
) -> None:
    # Bez správného hesla se neprozradí ani to, že je účet zablokovaný.
    user.is_active = False
    db_session.flush()

    response = client.post(URL, json={"email": "jan@example.cz", "password": "Spatne123"})

    assert response.status_code == 401


@pytest.mark.parametrize(
    "data",
    [{}, {"email": "jan@example.cz"}, {"password": "Heslo123"}, {"email": "", "password": ""}],
)
def test_missing_fields_return_422(client: TestClient, data: dict) -> None:
    response = client.post(URL, json=data)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


# --- Access token ------------------------------------------------------------


def test_token_expires_after_configured_time(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "access_token_expire_minutes", 30)
    now = datetime(2026, 11, 14, 12, 0, tzinfo=UTC)

    token = create_access_token(uuid.uuid4(), now=now)

    claims = jwt.decode(
        token.token,
        get_settings().jwt_secret_key,
        algorithms=["HS256"],
        options={"verify_exp": False},
    )
    assert token.expires_in == 30 * 60
    assert claims["exp"] - claims["iat"] == 30 * 60


def test_token_is_signed_with_secret_key() -> None:
    token = create_access_token(uuid.uuid4()).token

    with pytest.raises(jwt.InvalidSignatureError):
        jwt.decode(token, "jiny-klic-" * 4, algorithms=["HS256"])


def test_token_does_not_contain_sensitive_data(client: TestClient, user: User) -> None:
    token = client.post(URL, json={"email": "jan@example.cz", "password": "Heslo123"}).json()[
        "access_token"
    ]

    claims = decode(token)
    assert set(claims) == {"sub", "type", "iat", "exp", "jti"}


# --- Konfigurace tajného klíče ---------------------------------------------


def test_production_requires_own_secret_key() -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        Settings(_env_file=None, environment="production", jwt_secret_key=DEV_JWT_SECRET)


def test_production_rejects_short_secret_key() -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        Settings(_env_file=None, environment="production", jwt_secret_key="kratky")


def test_production_accepts_strong_secret_key() -> None:
    settings = Settings(
        _env_file=None,
        environment="production",
        jwt_secret_key="x" * 48,
        refresh_cookie_secure=True,
    )

    assert settings.jwt_secret_key == "x" * 48
