"""FastAPI dependencies pro ochranu endpointů přihlášením."""

from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import ForbiddenError, UnauthorizedError
from app.core.security import InvalidTokenError, decode_access_token
from app.modules.users.models import User

# auto_error=False: chybějící token ošetříme sami, aby chyba měla jednotný formát.
bearer_scheme = HTTPBearer(
    auto_error=False, description="Access token z /api/auth/login (bez slova Bearer)."
)


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    """Vrátí přihlášeného uživatele podle access tokenu v hlavičce Authorization.

    - chybějící, neplatný nebo prošlý token → 401,
    - uživatel už neexistuje → 401,
    - zablokovaný účet → 403.
    """
    if credentials is None:
        raise UnauthorizedError("Je potřeba se přihlásit.", code="not_authenticated")

    try:
        user_id = decode_access_token(credentials.credentials)
    except InvalidTokenError as exc:
        raise UnauthorizedError(str(exc), code="invalid_token") from exc

    user = db.get(User, user_id)
    if user is None:
        raise UnauthorizedError("Účet již neexistuje.", code="invalid_token")
    if not user.is_active:
        raise ForbiddenError("Účet je zablokovaný.", code="account_disabled")
    return user


# Zkratka pro použití v endpointech: def endpoint(user: CurrentUser) -> ...
CurrentUser = Annotated[User, Depends(get_current_user)]
