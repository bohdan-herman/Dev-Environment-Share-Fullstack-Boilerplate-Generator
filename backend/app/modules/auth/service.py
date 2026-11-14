"""Logika modulu auth – registrace uživatele."""

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ConflictError
from app.core.security import hash_password
from app.modules.auth.schemas import RegisterRequest
from app.modules.users import service as users_service
from app.modules.users.models import User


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
