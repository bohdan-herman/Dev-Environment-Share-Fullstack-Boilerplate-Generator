"""Ochrana průběhu přihlášení OAuth: state, PKCE a bezpečná návratová adresa.

Mezi odchodem na GitHub/Google a návratem si server pamatuje údaje v krátkodobé
podepsané httpOnly cookie:

- state – náhodná hodnota, kterou poskytovatel vrátí zpět; chrání proti podvrženému
  přihlášení (CSRF): cizí stránka nezná state z cookie uživatele,
- code_verifier – tajemství PKCE; poskytovatel vydá token jen tomu, kdo ho zná,
  takže ukradený kód z adresy je k ničemu,
- next – kam se má uživatel po přihlášení vrátit (jen adresa v rámci aplikace).
"""

import base64
import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import Response

from app.core.config import get_settings

FLOW_COOKIE_NAME = "oauth_flow"
FLOW_COOKIE_PATH = "/api/auth/oauth"
FLOW_LIFETIME = timedelta(minutes=10)
DEFAULT_NEXT = "/projects"


@dataclass(frozen=True)
class OAuthFlow:
    provider: str
    state: str
    code_verifier: str
    next: str
    # login = přihlášení / registrace; connect = připojení GitHubu k přihlášenému uživateli.
    mode: str = "login"
    user_id: str | None = None


def safe_next(value: str | None) -> str:
    """Návratová adresa jen v rámci aplikace (/cesta) – nikdy na cizí web (open redirect)."""
    if not value or not value.startswith("/") or value.startswith("//") or "\\" in value:
        return DEFAULT_NEXT
    return value


def code_challenge(code_verifier: str) -> str:
    """PKCE S256: base64url(SHA-256(verifier)) bez zarovnání."""
    digest = hashlib.sha256(code_verifier.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def new_flow(
    provider: str, next_url: str | None, *, mode: str = "login", user_id: str | None = None
) -> OAuthFlow:
    return OAuthFlow(
        provider=provider,
        state=secrets.token_urlsafe(32),
        code_verifier=secrets.token_urlsafe(64),
        next=safe_next(next_url),
        mode=mode,
        user_id=user_id,
    )


def encode_flow(flow: OAuthFlow, now: datetime | None = None) -> str:
    settings = get_settings()
    now = now or datetime.now(UTC)
    payload = {
        "typ": "oauth_flow",
        "provider": flow.provider,
        "state": flow.state,
        "verifier": flow.code_verifier,
        "next": flow.next,
        "mode": flow.mode,
        "user": flow.user_id,
        "exp": now + FLOW_LIFETIME,
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_flow(token: str | None) -> OAuthFlow | None:
    """Údaje z cookie; None, když chybí, vypršely nebo byly podvržené."""
    if not token:
        return None
    settings = get_settings()
    try:
        claims = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
        if claims.get("typ") != "oauth_flow":
            return None
        return OAuthFlow(
            provider=claims["provider"],
            state=claims["state"],
            code_verifier=claims["verifier"],
            next=safe_next(claims.get("next")),
            mode="connect" if claims.get("mode") == "connect" else "login",
            user_id=claims.get("user"),
        )
    except (jwt.PyJWTError, KeyError):
        return None


def set_flow_cookie(response: Response, flow: OAuthFlow) -> None:
    response.set_cookie(
        key=FLOW_COOKIE_NAME,
        value=encode_flow(flow),
        max_age=int(FLOW_LIFETIME.total_seconds()),
        path=FLOW_COOKIE_PATH,
        httponly=True,
        secure=get_settings().refresh_cookie_secure,
        # Lax: cookie se pošle i při návratu z GitHubu/Googlu (přechod na naši stránku).
        samesite="lax",
    )


def clear_flow_cookie(response: Response) -> None:
    response.delete_cookie(
        key=FLOW_COOKIE_NAME,
        path=FLOW_COOKIE_PATH,
        httponly=True,
        secure=get_settings().refresh_cookie_secure,
        samesite="lax",
    )
