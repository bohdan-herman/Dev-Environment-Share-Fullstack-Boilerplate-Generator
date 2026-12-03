"""Logika modulu auth – registrace, přihlášení, obnovení přihlášení a odhlášení."""

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, ForbiddenError, UnauthorizedError
from app.core.security import AccessToken, create_access_token, hash_password, verify_password
from app.modules.auth import refresh_tokens
from app.modules.auth.schemas import LoginRequest, RegisterRequest
from app.modules.users import service as users_service
from app.modules.users.models import User

# Hash náhodného hesla – ověřuje se proti němu, když uživatel neexistuje, aby odpověď
# trvala stejně dlouho a podle času nešlo poznat, zda je e-mail zaregistrovaný.
_DUMMY_HASH = hash_password("neexistujici-uzivatel-1")


def email_taken() -> ConflictError:
    return ConflictError(
        "Účet s tímto e-mailem již existuje.", code="email_taken", details={"field": "email"}
    )


def username_taken() -> ConflictError:
    return ConflictError(
        "Toto uživatelské jméno je již obsazené.",
        code="username_taken",
        details={"field": "username"},
    )


def register_user(db: Session, data: RegisterRequest) -> User:
    """Vytvoří nový účet. Heslo uloží jen jako hash.

    Vyhodí ConflictError, pokud je e-mail nebo jméno již použito.
    """
    if users_service.get_by_email(db, data.email):
        raise email_taken()
    if users_service.get_by_username(db, data.username):
        raise username_taken()

    user = User(
        email=data.email,
        username=data.username,
        password_hash=hash_password(data.password),
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        # Souběžná registrace se stejnými údaji – kontrolu výše předběhl jiný požadavek.
        db.rollback()
        if "email" in str(exc.orig):
            raise email_taken() from exc
        raise username_taken() from exc
    db.refresh(user)
    return user


def invalid_credentials() -> UnauthorizedError:
    return UnauthorizedError("Nesprávný e-mail nebo heslo.", code="invalid_credentials")


def authenticate(db: Session, data: LoginRequest) -> User:
    """Ověří přihlašovací údaje a vrátí uživatele.

    Pro neexistující e-mail i špatné heslo vyhodí stejnou chybu, aby nešlo zjistit,
    které e-maily jsou zaregistrované. Zablokovaný účet se prozradí jen se správným heslem.
    """
    user = users_service.get_by_email(db, data.email)
    if user is None:
        verify_password(data.password, _DUMMY_HASH)
        raise invalid_credentials()
    if user.password_hash is None:
        # Účet bez hesla (vytvořený přes GitHub/Google) – heslem se přihlásit nelze.
        verify_password(data.password, _DUMMY_HASH)
        raise invalid_credentials()
    if not verify_password(data.password, user.password_hash):
        raise invalid_credentials()
    if not user.is_active:
        raise ForbiddenError("Účet je zablokovaný.", code="account_disabled")
    return user


def login(db: Session, data: LoginRequest) -> tuple[AccessToken, str]:
    """Přihlásí uživatele. Vrací access token a refresh token (pro cookie)."""
    user = authenticate(db, data)
    _, raw_refresh_token = refresh_tokens.issue(db, user)
    db.commit()
    return create_access_token(user.id), raw_refresh_token


def refresh(db: Session, raw_refresh_token: str | None) -> tuple[AccessToken, str]:
    """Vymění refresh token za nový a vydá nový access token."""
    user, new_raw_refresh_token = refresh_tokens.rotate(db, raw_refresh_token)
    return create_access_token(user.id), new_raw_refresh_token


def logout(db: Session, raw_refresh_token: str | None) -> None:
    """Odhlásí uživatele – zneplatní jeho refresh token."""
    refresh_tokens.revoke(db, raw_refresh_token)
