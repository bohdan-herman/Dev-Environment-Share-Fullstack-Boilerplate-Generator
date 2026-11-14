"""Testy ochrany endpointů přihlášením (get_current_user) a GET /api/auth/me."""

import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import InvalidTokenError, create_access_token, decode_access_token
from app.modules.users.models import User

URL = "/api/auth/me"


@pytest.fixture
def user(db_session: Session) -> User:
    user = User(email="jan@example.cz", username="jan", password_hash="hash")
    db_session.add(user)
    db_session.flush()
    return user


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def sign(claims: dict, key: str | None = None, algorithm: str = "HS256") -> str:
    return jwt.encode(claims, key or get_settings().jwt_secret_key, algorithm=algorithm)


def valid_claims(user_id: uuid.UUID, **overrides) -> dict:
    now = datetime.now(UTC)
    return {
        "sub": str(user_id),
        "type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=15),
        **overrides,
    }


# --- Úspěch -------------------------------------------------------------------


def test_me_returns_current_user(client: TestClient, user: User) -> None:
    token = create_access_token(user.id).token

    response = client.get(URL, headers=bearer(token))

    assert response.status_code == 200
    assert response.json()["id"] == str(user.id)
    assert response.json()["username"] == "jan"
    assert "password_hash" not in response.json()


def test_full_flow_register_login_me(client: TestClient) -> None:
    client.post(
        "/api/auth/register",
        json={"email": "eva@example.cz", "username": "eva", "password": "Heslo123"},
    )
    login = client.post("/api/auth/login", json={"email": "eva@example.cz", "password": "Heslo123"})

    response = client.get(URL, headers=bearer(login.json()["access_token"]))

    assert response.status_code == 200
    assert response.json()["email"] == "eva@example.cz"


# --- Chybějící nebo neplatný token -------------------------------------------


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": ""},
        {"Authorization": "Bearer"},
        {"Authorization": "Basic amFuOkhlc2xvMTIz"},
    ],
    ids=["bez-hlavicky", "prazdna", "bez-tokenu", "jiny-typ"],
)
def test_missing_token_returns_401(client: TestClient, headers: dict) -> None:
    response = client.get(URL, headers=headers)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_garbage_token_returns_401(client: TestClient) -> None:
    response = client.get(URL, headers=bearer("toto-neni-jwt"))

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_token"


def test_tampered_token_returns_401(client: TestClient, user: User) -> None:
    token = create_access_token(user.id).token
    header, payload, signature = token.split(".")
    tampered = f"{header}.{payload}.{signature[:-2]}xx"

    response = client.get(URL, headers=bearer(tampered))

    assert response.status_code == 401


def test_token_signed_with_other_key_returns_401(client: TestClient, user: User) -> None:
    token = sign(valid_claims(user.id), key="utocnikuv-klic-" * 3)

    response = client.get(URL, headers=bearer(token))

    assert response.status_code == 401


def test_expired_token_returns_401(client: TestClient, user: User) -> None:
    past = datetime.now(UTC) - timedelta(hours=1)
    token = create_access_token(user.id, now=past).token

    response = client.get(URL, headers=bearer(token))

    assert response.status_code == 401
    assert response.json()["error"]["message"] == "Platnost přihlášení vypršela."


def test_unsigned_token_with_alg_none_returns_401(client: TestClient, user: User) -> None:
    token = jwt.encode(valid_claims(user.id), key=None, algorithm="none")

    response = client.get(URL, headers=bearer(token))

    assert response.status_code == 401


def test_token_of_wrong_type_returns_401(client: TestClient, user: User) -> None:
    token = sign(valid_claims(user.id, type="refresh"))

    response = client.get(URL, headers=bearer(token))

    assert response.status_code == 401


@pytest.mark.parametrize("missing", ["sub", "exp", "type"])
def test_token_without_required_claim_returns_401(
    client: TestClient, user: User, missing: str
) -> None:
    claims = valid_claims(user.id)
    del claims[missing]

    response = client.get(URL, headers=bearer(sign(claims)))

    assert response.status_code == 401


def test_token_with_invalid_subject_returns_401(client: TestClient) -> None:
    token = sign(valid_claims(uuid.uuid4(), sub="neni-uuid"))

    response = client.get(URL, headers=bearer(token))

    assert response.status_code == 401


# --- Stav účtu ---------------------------------------------------------------


def test_token_of_deleted_user_returns_401(client: TestClient) -> None:
    token = create_access_token(uuid.uuid4()).token

    response = client.get(URL, headers=bearer(token))

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_token"


def test_disabled_user_returns_403(client: TestClient, user: User, db_session: Session) -> None:
    token = create_access_token(user.id).token
    user.is_active = False
    db_session.flush()

    response = client.get(URL, headers=bearer(token))

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "account_disabled"


# --- decode_access_token -----------------------------------------------------


def test_decode_returns_user_id() -> None:
    user_id = uuid.uuid4()

    assert decode_access_token(create_access_token(user_id).token) == user_id


def test_decode_rejects_invalid_token() -> None:
    with pytest.raises(InvalidTokenError):
        decode_access_token("a.b.c")


def test_me_is_documented_as_protected(client: TestClient) -> None:
    schema = client.get("/api/openapi.json").json()

    assert schema["paths"]["/api/auth/me"]["get"]["security"] == [{"HTTPBearer": []}]
