"""Modul auth – registrace, přihlášení a tokeny."""

from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.auth import service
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
def login(data: LoginRequest, db: Annotated[Session, Depends(get_db)]) -> TokenResponse:
    """Přihlásí uživatele a vrátí access token (JWT)."""
    token = service.login(db, data)
    return TokenResponse(access_token=token.token, expires_in=token.expires_in)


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
