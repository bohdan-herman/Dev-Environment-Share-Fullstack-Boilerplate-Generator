"""Přihlášení přes OAuth – nalezení nebo vytvoření účtu podle identity od poskytovatele."""

import re
import unicodedata
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.crypto import encrypt_secret
from app.modules.auth import refresh_tokens
from app.modules.oauth.models import OAuthAccount
from app.modules.oauth.providers import OAuthIdentity
from app.modules.users import service as users_service
from app.modules.users.models import User

USERNAME_MIN, USERNAME_MAX = 3, 30


class OAuthLoginError(Exception):
    """Přihlášení se nepodařilo – kód se předá frontendu (?oauth_error=…)."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def username_base(hint: str | None) -> str:
    """Uživatelské jméno z přezdívky: bez diakritiky, jen povolené znaky, 3–30 znaků."""
    ascii_text = unicodedata.normalize("NFKD", hint or "").encode("ascii", "ignore").decode("ascii")
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "-", ascii_text).strip("-._")
    cleaned = cleaned[: USERNAME_MAX - 4]  # místo pro číselnou příponu
    return cleaned if len(cleaned) >= USERNAME_MIN else "uzivatel"


def unique_username(db: Session, hint: str | None) -> str:
    """Volné uživatelské jméno: přezdívka, případně s číslem (jan, jan2, jan3…)."""
    base = username_base(hint)
    candidate, number = base, 1
    while users_service.get_by_username(db, candidate) is not None:
        number += 1
        candidate = f"{base}{number}"
    return candidate


def store_token(account: OAuthAccount, identity: OAuthIdentity) -> None:
    """Uloží (zašifrovaný) přístupový token GitHubu – tím je GitHub připojený."""
    if identity.provider != "github" or not identity.access_token:
        return
    account.access_token_encrypted = encrypt_secret(identity.access_token)
    account.token_scope = identity.scope
    account.token_updated_at = datetime.now(UTC)


def find_account(db: Session, identity: OAuthIdentity) -> OAuthAccount | None:
    return db.scalar(
        select(OAuthAccount).where(
            OAuthAccount.provider == identity.provider,
            OAuthAccount.provider_user_id == identity.provider_user_id,
        )
    )


def login_with_identity(db: Session, identity: OAuthIdentity) -> tuple[User, str]:
    """Přihlásí uživatele podle identity od poskytovatele. Vrátí uživatele a refresh token.

    1. Účet u poskytovatele je už propojený → přihlásí jeho uživatele.
    2. Existuje uživatel se stejným (ověřeným) e-mailem → propojí účet s ním.
    3. Jinak vytvoří nového uživatele bez hesla.

    E-mail musí poskytovatel ověřit – jinak by šlo převzít cizí účet zadáním jeho e-mailu.
    """
    if not identity.email or not identity.email_verified:
        raise OAuthLoginError("email_unverified")

    account = find_account(db, identity)
    if account is not None:
        user = account.user
    else:
        user = users_service.get_by_email(db, identity.email)
        if user is None:
            user = User(
                email=identity.email.lower(),
                username=unique_username(db, identity.username_hint),
                password_hash=None,
            )
            db.add(user)
            db.flush()
        account = OAuthAccount(
            user_id=user.id, provider=identity.provider, provider_user_id=identity.provider_user_id
        )
        db.add(account)

    if not user.is_active:
        db.rollback()
        raise OAuthLoginError("account_disabled")

    account.email = identity.email
    account.login = identity.username_hint
    account.last_login_at = datetime.now(UTC)
    # Přihlášení přes GitHub zároveň připojí GitHub (vlastní limit API, seznam repozitářů).
    store_token(account, identity)
    try:
        _, raw_refresh_token = refresh_tokens.issue(db, user)
        db.commit()
    except IntegrityError as exc:
        # Souběžné přihlášení stejným účtem – stačí to zkusit znovu.
        db.rollback()
        raise OAuthLoginError("try_again") from exc
    return user, raw_refresh_token


def connect_github(db: Session, user: User, identity: OAuthIdentity) -> OAuthAccount:
    """Připojí GitHub k přihlášenému uživateli (uloží token k jeho propojenému účtu).

    Účet GitHubu propojený s jiným uživatelem připojit nejde. Když měl uživatel připojený
    jiný účet GitHubu, nahradí se novým.
    """
    if identity.provider != "github" or not identity.access_token:
        raise OAuthLoginError("provider_error")
    account = find_account(db, identity)
    if account is not None and account.user_id != user.id:
        raise OAuthLoginError("github_linked_elsewhere")
    if account is None:
        account = db.scalar(
            select(OAuthAccount).where(
                OAuthAccount.user_id == user.id, OAuthAccount.provider == "github"
            )
        )
        if account is None:
            account = OAuthAccount(user_id=user.id, provider="github")
            db.add(account)
        account.provider_user_id = identity.provider_user_id
    account.email = identity.email
    account.login = identity.username_hint
    store_token(account, identity)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise OAuthLoginError("try_again") from exc
    return account
