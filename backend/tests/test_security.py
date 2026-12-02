"""Testy hashování hesel a pravidel pro sílu hesla."""

import pytest

from app.core.config import get_settings
from app.core.security import (
    hash_password,
    password_problems,
    validate_password_strength,
    verify_password,
)

# --- Hashování -------------------------------------------------------------


def test_hash_is_not_the_password() -> None:
    password_hash = hash_password("Heslo123")

    assert password_hash != "Heslo123"
    assert "Heslo123" not in password_hash
    assert password_hash.startswith("$2b$")


def test_correct_password_is_verified() -> None:
    password_hash = hash_password("Heslo123")

    assert verify_password("Heslo123", password_hash) is True


@pytest.mark.parametrize("wrong", ["heslo123", "Heslo1234", "Heslo12", "", " Heslo123"])
def test_wrong_password_is_rejected(wrong: str) -> None:
    password_hash = hash_password("Heslo123")

    assert verify_password(wrong, password_hash) is False


def test_same_password_gives_different_hashes() -> None:
    # Náhodná sůl – dva stejné hesla nejdou podle hashe poznat.
    first, second = hash_password("Heslo123"), hash_password("Heslo123")

    assert first != second
    assert verify_password("Heslo123", first)
    assert verify_password("Heslo123", second)


def test_password_with_diacritics_works() -> None:
    password_hash = hash_password("Příliš123žluťoučký")

    assert verify_password("Příliš123žluťoučký", password_hash)
    assert not verify_password("Prilis123zlutoucky", password_hash)


@pytest.mark.parametrize("invalid_hash", ["", "neplatny-hash", "$2b$04$kratky"])
def test_invalid_hash_returns_false(invalid_hash: str) -> None:
    assert verify_password("Heslo123", invalid_hash) is False


def test_hash_uses_configured_rounds(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "bcrypt_rounds", 5)

    assert hash_password("Heslo123").startswith("$2b$05$")


def test_default_rounds_are_secure() -> None:
    from app.core.config import Settings

    assert Settings(_env_file=None).bcrypt_rounds >= 12


# --- Síla hesla ------------------------------------------------------------


@pytest.mark.parametrize(
    "password",
    [
        "Heslo123",
        "abcdefg1",
        "1234567a",
        "dlouhé heslo s mezerou 42",
        "Příliš123žluťoučký",
        "x" * 71 + "1",
    ],
)
def test_strong_passwords_are_accepted(password: str) -> None:
    assert password_problems(password) == []
    assert validate_password_strength(password) == password


@pytest.mark.parametrize(
    ("password", "expected"),
    [
        ("Ab1", "alespoň 8 znaků"),
        ("", "alespoň 8 znaků"),
        ("abcdefgh", "číslici"),
        ("12345678", "písmeno"),
        ("!!!!????", "písmeno"),
        (" Heslo123", "mezerou"),
        ("Heslo123 ", "mezerou"),
        ("x" * 72 + "1", "příliš dlouhé"),
        ("ř" * 36 + "1", "příliš dlouhé"),  # 73 bajtů v UTF-8
    ],
)
def test_weak_passwords_are_rejected(password: str, expected: str) -> None:
    problems = password_problems(password)

    assert any(expected in problem for problem in problems)
    with pytest.raises(ValueError, match=expected):
        validate_password_strength(password)


def test_all_problems_are_reported_at_once() -> None:
    assert len(password_problems("abc")) == 2  # krátké a bez číslice
