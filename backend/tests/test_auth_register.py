"""Testy registrace uživatele (POST /api/auth/register)."""

import subprocess
import sys

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import BACKEND_DIR
from app.core.security import verify_password
from app.modules.users import service as users_service
from app.modules.users.models import User

URL = "/api/auth/register"
VALID = {"email": "jan@example.cz", "username": "jan_novak", "password": "Heslo123"}


def register(client: TestClient, **overrides: str):
    return client.post(URL, json={**VALID, **overrides})


# --- Úspěšná registrace ----------------------------------------------------


def test_register_returns_201_and_user(client: TestClient) -> None:
    response = register(client)

    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "jan@example.cz"
    assert body["username"] == "jan_novak"
    assert body["is_active"] is True
    assert set(body) == {"id", "email", "username", "is_active", "created_at"}


def test_response_never_contains_password(client: TestClient) -> None:
    response = register(client)

    assert "Heslo123" not in response.text
    assert "password" not in response.text
    assert "$2b$" not in response.text


def test_only_password_hash_is_stored(client: TestClient, db_session: Session) -> None:
    register(client)

    user = db_session.scalars(select(User)).one()
    assert user.password_hash != "Heslo123"
    assert verify_password("Heslo123", user.password_hash)


def test_email_is_normalized(client: TestClient) -> None:
    response = register(client, email="  Jan.Novak@Example.CZ ")

    assert response.status_code == 201
    assert response.json()["email"] == "jan.novak@example.cz"


def test_username_is_trimmed_but_keeps_case(client: TestClient) -> None:
    response = register(client, username="  Jan_Novak  ")

    assert response.status_code == 201
    assert response.json()["username"] == "Jan_Novak"


# --- Duplicity ---------------------------------------------------------------


@pytest.mark.parametrize("email", ["jan@example.cz", "JAN@example.cz", " Jan@Example.cz "])
def test_duplicate_email_returns_409(client: TestClient, email: str) -> None:
    register(client)

    response = register(client, email=email, username="jiny_uzivatel")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "email_taken"
    assert response.json()["error"]["details"] == {"field": "email"}


@pytest.mark.parametrize("username", ["jan_novak", "JAN_NOVAK", "Jan_Novak"])
def test_duplicate_username_returns_409(client: TestClient, username: str) -> None:
    register(client)

    response = register(client, email="jiny@example.cz", username=username)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "username_taken"


def test_duplicate_does_not_create_second_user(client: TestClient, db_session: Session) -> None:
    register(client)
    register(client, username="jiny_uzivatel")

    assert len(db_session.scalars(select(User)).all()) == 1


def test_concurrent_registration_is_caught_by_database(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Když kontrolu v aplikaci předběhne jiný požadavek, zachytí duplicitu databáze."""
    register(client)
    monkeypatch.setattr(users_service, "get_by_email", lambda db, email: None)

    response = register(client, username="jiny_uzivatel")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "email_taken"


# --- Neplatná vstupní data -------------------------------------------------


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("email", "neni-email"),
        ("email", "jan@"),
        ("email", ""),
        ("username", "ab"),
        ("username", "a" * 31),
        ("username", "jan novák"),
        ("username", "jan@novak"),
        ("password", "kratke1"),
        ("password", "beznumeru"),
        ("password", "12345678"),
    ],
)
def test_invalid_input_returns_422(client: TestClient, field: str, value: str) -> None:
    response = register(client, **{field: value})

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert [detail["field"] for detail in error["details"]] == [f"body.{field}"]


def test_weak_password_message_is_in_czech(client: TestClient) -> None:
    response = register(client, password="heslo")

    message = response.json()["error"]["details"][0]["message"]
    assert message.startswith("Heslo musí mít alespoň 8 znaků.")
    assert "Value error" not in message


@pytest.mark.parametrize("missing", ["email", "username", "password"])
def test_missing_field_returns_422(client: TestClient, missing: str) -> None:
    data = {key: value for key, value in VALID.items() if key != missing}

    response = client.post(URL, json=data)

    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == f"body.{missing}"


def test_invalid_input_does_not_create_user(client: TestClient, db_session: Session) -> None:
    register(client, password="slabe")

    assert db_session.scalars(select(User)).all() == []


# --- Aplikace ----------------------------------------------------------------


def test_app_registers_all_models_on_startup() -> None:
    """Regrese: bez načtení všech modelů padala registrace s chybou 500.

    Spouští se v novém procesu, aby modely nenačetl jiný test.
    """
    code = "from sqlalchemy.orm import configure_mappers\nimport app.main\nconfigure_mappers()\n"
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=BACKEND_DIR, capture_output=True, text=True
    )

    assert result.returncode == 0, result.stderr
