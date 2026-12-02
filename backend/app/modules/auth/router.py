"""Modul auth – registrace, přihlášení a tokeny."""

from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.modules.auth import service
from app.modules.auth.cookies import clear_refresh_cookie, set_refresh_cookie
from app.modules.auth.dependencies import CurrentUser
from app.modules.auth.schemas import LoginRequest, RegisterRequest, TokenResponse
from app.modules.users.schemas import UserRead

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    responses={
        409: {"description": "E-mail nebo uživatelské jméno je již použito."},
        422: {"description": "Neplatná vstupní data (např. slabé heslo)."},
    },
)
def register(data: RegisterRequest, db: Annotated[Session, Depends(get_db)]) -> UserRead:
    """Zaregistruje nového uživatele."""
    user = service.register_user(db, data)
    return UserRead.model_validate(user)


@router.post(
    "/login",
    responses={
        401: {"description": "Nesprávný e-mail nebo heslo."},
        403: {"description": "Účet je zablokovaný."},
    },
)
def login(
    data: LoginRequest, response: Response, db: Annotated[Session, Depends(get_db)]
) -> TokenResponse:
    """Přihlásí uživatele. Vrátí access token (JWT) a refresh token uloží do httpOnly cookie."""
    token, raw_refresh_token = service.login(db, data)
    set_refresh_cookie(response, raw_refresh_token)
    return TokenResponse(access_token=token.token, expires_in=token.expires_in)


# Název cookie je konfigurovatelný, proto se čte přes alias z nastavení.
RefreshCookie = Annotated[str | None, Cookie(alias=get_settings().refresh_cookie_name)]


@router.post(
    "/refresh",
    responses={401: {"description": "Refresh token chybí, vypršel nebo byl zneplatněn."}},
)
def refresh(
    response: Response, db: Annotated[Session, Depends(get_db)], refresh_token: RefreshCookie = None
) -> TokenResponse:
    """Obnoví přihlášení: vymění refresh token z cookie za nový a vrátí nový access token."""
    token, new_raw_refresh_token = service.refresh(db, refresh_token)
    set_refresh_cookie(response, new_raw_refresh_token)
    return TokenResponse(access_token=token.token, expires_in=token.expires_in)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    response: Response, db: Annotated[Session, Depends(get_db)], refresh_token: RefreshCookie = None
) -> None:
    """Odhlásí uživatele: zneplatní refresh token a smaže cookie. Lze volat opakovaně."""
    service.logout(db, refresh_token)
    clear_refresh_cookie(response)


@router.get(
    "/me",
    responses={
        401: {"description": "Uživatel není přihlášen nebo je token neplatný."},
        403: {"description": "Účet je zablokovaný."},
    },
)
def me(user: CurrentUser) -> UserRead:
    """Vrátí profil přihlášeného uživatele."""
    return UserRead.model_validate(user)
