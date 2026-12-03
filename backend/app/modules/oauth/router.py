"""Modul oauth – přihlášení přes GitHub a Google.

Průběh (Authorization Code + PKCE):

1. GET /api/auth/oauth/{provider}/start – uloží state a PKCE do cookie a přesměruje
   uživatele na přihlášení u poskytovatele,
2. poskytovatel vrátí uživatele na GET /api/auth/oauth/{provider}/callback s kódem,
3. server ověří state, vymění kód za token, zjistí identitu, přihlásí uživatele
   (refresh token do cookie jako u běžného přihlášení) a přesměruje ho do aplikace.

Chyby se nevracejí jako JSON – uživatel je v prohlížeči, proto se přesměruje na
/login?oauth_error=<kód> a frontend ukáže srozumitelnou hlášku.
"""

import secrets
import uuid
from typing import Annotated
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Cookie, Depends
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.modules.auth.cookies import set_refresh_cookie
from app.modules.oauth import service
from app.modules.oauth.flow import (
    FLOW_COOKIE_NAME,
    clear_flow_cookie,
    code_challenge,
    decode_flow,
    new_flow,
    set_flow_cookie,
)
from app.modules.oauth.providers import (
    PROVIDER_NAMES,
    OAuthIdentity,
    OAuthProviderError,
    available_providers,
    build_provider,
    get_oauth_http,
)
from app.modules.users.models import User

router = APIRouter(prefix="/auth/oauth", tags=["oauth"])

Http = Annotated[httpx.Client, Depends(get_oauth_http)]


class OAuthProviderOut(BaseModel):
    id: str
    name: str


def callback_url(provider: str) -> str:
    """Adresa návratu od poskytovatele – musí být povolená v nastavení OAuth aplikace."""
    settings = get_settings()
    base = settings.oauth_redirect_base_url.rstrip("/")
    return f"{base}{settings.api_prefix}/auth/oauth/{provider}/callback"


def redirect_to_app(path: str) -> RedirectResponse:
    response = RedirectResponse(f"{get_settings().frontend_url.rstrip('/')}{path}", status_code=302)
    clear_flow_cookie(response)
    return response


def fail(code: str, mode: str = "login") -> RedirectResponse:
    """Neúspěch – zpět na přihlášení (nebo na Můj účet při připojování) s kódem chyby."""
    if mode == "connect":
        return redirect_to_app(f"/account?{urlencode({'github_error': code})}")
    return redirect_to_app(f"/login?{urlencode({'oauth_error': code})}")


@router.get("/providers")
def list_providers() -> list[OAuthProviderOut]:
    """Poskytovatelé, přes které se lze přihlásit (mají nastavené klíče)."""
    return [OAuthProviderOut(id=p, name=PROVIDER_NAMES[p]) for p in available_providers()]


@router.get(
    "/{provider}/start",
    response_class=RedirectResponse,
    status_code=302,
    responses={302: {"description": "Přesměrování na přihlášení u poskytovatele."}},
)
def start(provider: str, http: Http, next: str | None = None) -> RedirectResponse:  # noqa: A002
    """Zahájí přihlášení: přesměruje na GitHub/Google. `next` = kam se vrátit po přihlášení."""
    oauth = build_provider(provider, http)
    if oauth is None:
        return fail("not_configured")
    flow = new_flow(provider, next)
    response = RedirectResponse(
        oauth.authorize_url(
            redirect_uri=callback_url(provider),
            state=flow.state,
            code_challenge=code_challenge(flow.code_verifier),
        ),
        status_code=302,
    )
    set_flow_cookie(response, flow)
    return response


@router.get(
    "/{provider}/callback",
    response_class=RedirectResponse,
    status_code=302,
    responses={302: {"description": "Přesměrování do aplikace (nebo na přihlášení s chybou)."}},
)
def callback(
    provider: str,
    http: Http,
    db: Annotated[Session, Depends(get_db)],
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    flow_cookie: Annotated[str | None, Cookie(alias=FLOW_COOKIE_NAME)] = None,
) -> RedirectResponse:
    """Návrat od poskytovatele: ověří state, zjistí identitu a přihlásí uživatele."""
    flow = decode_flow(flow_cookie)
    mode = flow.mode if flow else "login"
    if error:
        # access_denied = uživatel přihlášení u poskytovatele zrušil.
        return fail("cancelled" if error == "access_denied" else "provider_error", mode)

    valid = (
        flow is not None
        and flow.provider == provider
        and state is not None
        and secrets.compare_digest(state, flow.state)
        and bool(code)
    )
    oauth = build_provider(provider, http)
    if not valid or flow is None or code is None:
        return fail("invalid_state", mode)
    if oauth is None:
        return fail("not_configured", mode)

    try:
        identity = oauth.fetch_identity(
            code=code, redirect_uri=callback_url(provider), code_verifier=flow.code_verifier
        )
    except OAuthProviderError:
        return fail("provider_error", flow.mode)

    if flow.mode == "connect":
        return finish_connect(db, flow.user_id, flow.next, identity)

    try:
        _, raw_refresh_token = service.login_with_identity(db, identity)
    except service.OAuthLoginError as exc:
        return fail(exc.code)

    response = redirect_to_app(flow.next)
    set_refresh_cookie(response, raw_refresh_token)
    return response


def finish_connect(
    db: Session, user_id: str | None, next_path: str, identity: OAuthIdentity
) -> RedirectResponse:
    """Dokončí připojení GitHubu k uživateli, který ho zahájil (stránka Můj účet)."""
    user = db.get(User, uuid.UUID(user_id)) if user_id else None
    if user is None or not user.is_active:
        return fail("invalid_state", "connect")
    try:
        service.connect_github(db, user, identity)
    except service.OAuthLoginError as exc:
        return fail(exc.code, "connect")
    return redirect_to_app(next_path)
