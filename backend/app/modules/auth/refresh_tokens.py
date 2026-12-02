"""Refresh tokeny – vydání, rotace a zneplatnění.

Postup:
1. Při přihlášení se vydá náhodný refresh token, do databáze se uloží jen jeho hash.
2. POST /auth/refresh token vymění za nový (rotace) a vydá nový access token.
3. Pokud někdo použije už vyměněný token, jde pravděpodobně o krádež – zneplatní
   se všechny tokeny uživatele a musí se znovu přihlásit.
4. Odhlášení token zneplatní.
"""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import UnauthorizedError
from app.modules.auth.models import RefreshToken
from app.modules.users.models import User


def hash_token(raw_token: str) -> str:
    """SHA-256 hash tokenu. Token je náhodný a dlouhý, pomalý hash (bcrypt) není potřeba."""
    return hashlib.sha256(raw_token.encode()).hexdigest()


def invalid_refresh_token() -> UnauthorizedError:
    return UnauthorizedError(
        "Přihlášení vypršelo, přihlaste se prosím znovu.", code="invalid_refresh_token"
    )


def _now() -> datetime:
    return datetime.now(UTC)


def issue(db: Session, user: User) -> tuple[RefreshToken, str]:
    """Vytvoří nový refresh token. Vrací záznam a token v čitelné podobě (jen pro cookie)."""
    raw_token = secrets.token_urlsafe(48)
    lifetime = timedelta(days=get_settings().refresh_token_expire_days)
    record = RefreshToken(
        user_id=user.id, token_hash=hash_token(raw_token), expires_at=_now() + lifetime
    )
    db.add(record)
    db.flush()
    return record, raw_token


def revoke_all(db: Session, user_id: object) -> None:
    """Zneplatní všechny aktivní refresh tokeny uživatele."""
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=_now())
    )


def rotate(db: Session, raw_token: str | None) -> tuple[User, str]:
    """Vymění platný refresh token za nový a vrátí uživatele a nový token.

    Vyhodí UnauthorizedError, pokud token chybí, neexistuje, vypršel, byl zneplatněn
    nebo patří zablokovanému účtu.
    """
    if not raw_token:
        raise invalid_refresh_token()

    record = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_token)))
    if record is None:
        raise invalid_refresh_token()

    if record.revoked_at is not None:
        # Opakované použití vyměněného tokenu – nejspíš ukradený token.
        revoke_all(db, record.user_id)
        db.commit()
        raise invalid_refresh_token()

    user = db.get(User, record.user_id)
    if record.expires_at <= _now() or user is None or not user.is_active:
        raise invalid_refresh_token()

    new_record, new_raw_token = issue(db, user)
    record.revoked_at = _now()
    record.replaced_by_id = new_record.id
    db.commit()
    return user, new_raw_token


def revoke(db: Session, raw_token: str | None) -> None:
    """Zneplatní token (odhlášení). Neznámý nebo chybějící token se tiše ignoruje."""
    if not raw_token:
        return
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.token_hash == hash_token(raw_token), RefreshToken.revoked_at.is_(None))
        .values(revoked_at=_now())
    )
    db.commit()
