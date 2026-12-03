"""Připojený GitHub – přístupový token uživatele a klient GitHubu, který ho používá.

S připojeným GitHubem jdou požadavky uživatele na GitHub z jeho vlastního limitu
(5000 za hodinu) místo sdíleného limitu serveru a lze vypsat jeho repozitáře.
Token má jen oprávnění ke čtení profilu a e-mailu – soukromé repozitáře nevidí.
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.crypto import decrypt_secret
from app.modules.oauth.models import OAuthAccount
from app.modules.projects.github_client import GitHubClient, create_http_client
from app.modules.users.models import User


def github_account(db: Session, user_id: uuid.UUID) -> OAuthAccount | None:
    return db.scalar(
        select(OAuthAccount).where(
            OAuthAccount.user_id == user_id, OAuthAccount.provider == "github"
        )
    )


def github_token(db: Session, user_id: uuid.UUID) -> str | None:
    """Přístupový token připojeného GitHubu (None = GitHub není připojený)."""
    account = github_account(db, user_id)
    return decrypt_secret(account.access_token_encrypted) if account else None


def disconnect(db: Session, user_id: uuid.UUID) -> None:
    """Odpojí GitHub – smaže token. Přihlašování přes GitHub zůstává."""
    account = github_account(db, user_id)
    if account is not None and account.access_token_encrypted is not None:
        account.access_token_encrypted = None
        account.token_scope = None
        account.token_updated_at = None
        db.commit()


@contextmanager
def github_client_for(db: Session, user_id: uuid.UUID | None) -> Iterator[GitHubClient]:
    """Klient GitHubu za uživatele: s jeho tokenem, nebo (bez připojení) se sdíleným limitem."""
    if get_settings().github_fake:
        from app.modules.projects.github_fake import FakeGitHubClient

        yield FakeGitHubClient()  # type: ignore[misc]
        return
    token = github_token(db, user_id) if user_id else None
    with create_http_client(token) as http:
        yield GitHubClient(http)


def has_github_token(db: Session, user_id: uuid.UUID) -> bool:
    """Má uživatel připojený GitHub? (Bez rozšifrování tokenu – jen pro rozhodování.)"""
    account = github_account(db, user_id)
    return account is not None and account.access_token_encrypted is not None


def is_connected(db: Session, user: User) -> bool:
    return github_token(db, user.id) is not None
