"""Modul github_account – připojení GitHubu k účtu, limit API a repozitáře uživatele."""

from datetime import datetime
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import ConflictError
from app.modules.auth.dependencies import CurrentUser
from app.modules.github_account import service
from app.modules.github_account.dependencies import UserGitHub
from app.modules.oauth.flow import code_challenge, new_flow, safe_next, set_flow_cookie
from app.modules.oauth.providers import build_provider, get_oauth_http
from app.modules.oauth.router import callback_url
from app.modules.projects.models import Project

router = APIRouter(prefix="/github", tags=["github"])

Db = Annotated[Session, Depends(get_db)]
OAuthHttp = Annotated[httpx.Client, Depends(get_oauth_http)]
AUTH_RESPONSES: dict[int | str, dict] = {401: {"description": "Uživatel není přihlášen."}}


class RateLimitOut(BaseModel):
    limit: int
    remaining: int
    reset_at: datetime


class GitHubStatus(BaseModel):
    connected: bool
    # Přezdívka na GitHubu (jen připojený GitHub).
    login: str | None
    connected_at: datetime | None
    # Limit požadavků, ze kterého jdou požadavky uživatele (vlastní, nebo sdílený serveru).
    rate_limit: RateLimitOut | None


class ConnectRequest(BaseModel):
    next: str | None = None


class ConnectResponse(BaseModel):
    # Kam má prohlížeč přejít (přihlášení na GitHubu).
    authorize_url: str


class RepositoryOut(BaseModel):
    full_name: str
    html_url: str
    description: str | None
    language: str | None
    stars: int
    updated_at: datetime | None
    fork: bool
    # Uživatel už repozitář přidal jako projekt.
    already_added: bool


def github_not_configured() -> ConflictError:
    return ConflictError(
        "Připojení GitHubu není na serveru nastavené.", code="github_not_configured"
    )


def github_not_connected() -> ConflictError:
    return ConflictError(
        "Nejdřív připojte GitHub na stránce Můj účet.", code="github_not_connected"
    )


@router.get("/status", responses=AUTH_RESPONSES)
def get_status(user: CurrentUser, db: Db, github: UserGitHub) -> GitHubStatus:
    """Je GitHub připojený a kolik požadavků na GitHub uživateli zbývá."""
    account = service.github_account(db, user.id)
    connected = service.is_connected(db, user)
    try:
        limit = github.get_rate_limit()
        rate_limit = RateLimitOut(
            limit=limit.limit, remaining=limit.remaining, reset_at=limit.reset_at
        )
    except Exception:  # noqa: BLE001 – limit je jen doplňující údaj
        rate_limit = None
        # Odmítnutý token mezitím odpojila dependency – stav načteme znovu.
        connected = service.is_connected(db, user)
    return GitHubStatus(
        connected=connected,
        login=account.login if account and connected else None,
        connected_at=account.token_updated_at if account and connected else None,
        rate_limit=rate_limit,
    )


@router.post(
    "/connect",
    responses={**AUTH_RESPONSES, 409: {"description": "Připojení GitHubu není nastavené."}},
)
def connect(
    data: ConnectRequest, user: CurrentUser, response: Response, http: OAuthHttp
) -> ConnectResponse:
    """Zahájí připojení GitHubu: vrátí adresu přihlášení na GitHubu a uloží state do cookie.

    Prohlížeč pak přejde na `authorize_url`; GitHub uživatele vrátí na společný callback,
    který token uloží k jeho účtu.
    """
    settings = get_settings()
    if settings.oauth_fake and not settings.github_fake:
        # Falešný poskytovatel nevydá skutečný token, se kterým by šlo volat GitHub.
        raise ConflictError(
            "Ve zkušebním režimu (OAUTH_FAKE) nejde připojit skutečný GitHub. "
            "Doplňte klíče GitHub OAuth do .env a OAUTH_FAKE vypněte.",
            code="github_fake_mode",
        )
    oauth = build_provider("github", http)
    if oauth is None:
        raise github_not_configured()
    flow = new_flow(
        "github",
        safe_next(data.next or "/account?github=connected"),
        mode="connect",
        user_id=str(user.id),
    )
    set_flow_cookie(response, flow)
    return ConnectResponse(
        authorize_url=oauth.authorize_url(
            redirect_uri=callback_url("github"),
            state=flow.state,
            code_challenge=code_challenge(flow.code_verifier),
        )
    )


@router.delete("/connection", status_code=status.HTTP_204_NO_CONTENT, responses=AUTH_RESPONSES)
def disconnect(user: CurrentUser, db: Db) -> None:
    """Odpojí GitHub (smaže uložený token). Přihlašování přes GitHub zůstává."""
    service.disconnect(db, user.id)


@router.get(
    "/repos",
    responses={**AUTH_RESPONSES, 409: {"description": "GitHub není připojený."}},
)
def list_repositories(user: CurrentUser, db: Db, github: UserGitHub) -> list[RepositoryOut]:
    """Veřejné repozitáře připojeného uživatele, naposledy změněné první."""
    if not service.is_connected(db, user):
        raise github_not_connected()
    added = set(db.scalars(select(func.lower(Project.repo_url)).where(Project.owner_id == user.id)))
    return [
        RepositoryOut(
            full_name=repo.full_name,
            html_url=repo.html_url,
            description=repo.description,
            language=repo.language,
            stars=repo.stars,
            updated_at=repo.updated_at,
            fork=repo.fork,
            already_added=repo.html_url.lower() in added,
        )
        for repo in github.list_user_repositories()
    ]
