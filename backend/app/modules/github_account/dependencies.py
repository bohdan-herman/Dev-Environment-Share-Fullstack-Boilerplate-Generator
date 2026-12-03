"""FastAPI dependency: klient GitHubu za přihlášeného uživatele."""

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.auth.dependencies import CurrentUser
from app.modules.github_account.service import disconnect, github_client_for
from app.modules.projects.github_client import GitHubClient, GitHubTokenRejectedError


def get_user_github_client(
    user: CurrentUser, db: Annotated[Session, Depends(get_db)]
) -> Iterator[GitHubClient]:
    """Klient s tokenem připojeného GitHubu uživatele (jinak se sdíleným limitem serveru).

    Když GitHub token odmítne (uživatel ho zrušil), GitHub se odpojí a uživatel dostane
    hlášku, ať ho připojí znovu.
    """
    with github_client_for(db, user.id) as client:
        try:
            yield client
        except GitHubTokenRejectedError:
            db.rollback()
            disconnect(db, user.id)
            raise


UserGitHub = Annotated[GitHubClient, Depends(get_user_github_client)]
