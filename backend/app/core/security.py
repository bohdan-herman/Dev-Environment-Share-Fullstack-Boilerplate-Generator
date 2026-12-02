"""Bezpečnost – hashování hesel (bcrypt), pravidla pro sílu hesla a JWT tokeny."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import bcrypt
import jwt

from app.core.config import get_settings

PASSWORD_MIN_LENGTH = 8
# bcrypt zpracuje nejvýše 72 bajtů – delší heslo by se oříznulo, proto ho nepovolujeme.
PASSWORD_MAX_BYTES = 72


def hash_password(password: str) -> str:
    """Vrátí bcrypt hash hesla. Každé volání použije novou náhodnou sůl."""
    salt = bcrypt.gensalt(rounds=get_settings().bcrypt_rounds)
    return bcrypt.hashpw(password.encode(), salt).decode()


def verify_password(password: str, password_hash: str) -> bool:
    """Ověří heslo proti uloženému hashi. Při neplatném hashi nebo heslu vrátí False."""
    try:
        return bcrypt.checkpw(password.encode(), password_hash.encode())
    except ValueError:
        return False


def password_problems(password: str) -> list[str]:
    """Vrátí seznam porušených pravidel pro heslo (prázdný seznam = heslo je v pořádku)."""
    problems: list[str] = []
    if len(password) < PASSWORD_MIN_LENGTH:
        problems.append(f"Heslo musí mít alespoň {PASSWORD_MIN_LENGTH} znaků.")
    if len(password.encode()) > PASSWORD_MAX_BYTES:
        problems.append("Heslo je příliš dlouhé.")
    if not any(char.isalpha() for char in password):
        problems.append("Heslo musí obsahovat alespoň jedno písmeno.")
    if not any(char.isdigit() for char in password):
        problems.append("Heslo musí obsahovat alespoň jednu číslici.")
    if password != password.strip():
        problems.append("Heslo nesmí začínat ani končit mezerou.")
    return problems


def validate_password_strength(password: str) -> str:
    """Vrátí heslo, pokud splňuje pravidla, jinak vyhodí ValueError se všemi důvody.

    Hodí se jako validátor v Pydantic schématech (registrace, změna hesla).
    """
    problems = password_problems(password)
    if problems:
        raise ValueError(" ".join(problems))
    return password


# --- JWT access token ------------------------------------------------------


@dataclass(frozen=True)
class AccessToken:
    """Vydaný access token a doba jeho platnosti v sekundách."""

    token: str
    expires_in: int


def create_access_token(user_id: uuid.UUID, now: datetime | None = None) -> AccessToken:
    """Vytvoří podepsaný krátkodobý access token pro uživatele.

    Obsah (claims): sub = id uživatele, type = "access", iat = čas vydání,
    exp = čas vypršení, jti = jedinečné id tokenu.
    """
    settings = get_settings()
    issued_at = now or datetime.now(UTC)
    lifetime = timedelta(minutes=settings.access_token_expire_minutes)
    payload = {
        "sub": str(user_id),
        "type": "access",
        "iat": issued_at,
        "exp": issued_at + lifetime,
        "jti": uuid.uuid4().hex,
    }
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return AccessToken(token=token, expires_in=int(lifetime.total_seconds()))


class InvalidTokenError(Exception):
    """Token je neplatný, podvržený, vypršel nebo není access token."""


def decode_access_token(token: str) -> uuid.UUID:
    """Ověří podpis, platnost a typ access tokenu a vrátí id uživatele.

    Algoritmus je pevně daný – token s jiným algoritmem (např. "none") se odmítne.
    """
    settings = get_settings()
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "exp", "iat", "type"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise InvalidTokenError("Platnost přihlášení vypršela.") from exc
    except jwt.PyJWTError as exc:
        raise InvalidTokenError("Neplatný token.") from exc

    if claims["type"] != "access":
        raise InvalidTokenError("Neplatný typ tokenu.")
    try:
        return uuid.UUID(claims["sub"])
    except (ValueError, TypeError) as exc:
        raise InvalidTokenError("Neplatný token.") from exc
