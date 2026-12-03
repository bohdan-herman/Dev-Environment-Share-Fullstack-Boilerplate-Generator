"""Poskytovatelé přihlášení OAuth 2.0: GitHub a Google (a falešní pro testy).

Každý poskytovatel umí dvě věci:

1. sestavit adresu, kam se uživatel přesměruje k přihlášení (authorize_url),
2. vyměnit kód z návratu za token a zjistit, kdo se přihlásil (fetch_identity).

Žádá se jen o identitu a e-mail – aplikace k ničemu dalšímu přístup nedostane.
"""

from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

import httpx

from app.core.config import Settings, get_settings

PROVIDER_NAMES: dict[str, str] = {"github": "GitHub", "google": "Google"}


@dataclass(frozen=True)
class OAuthIdentity:
    """Kdo se přihlásil – údaje od poskytovatele."""

    provider: str
    # Stálé ID účtu u poskytovatele.
    provider_user_id: str
    email: str | None
    # Poskytovatel ověřil, že e-mail uživateli patří.
    email_verified: bool
    # Přezdívka (GitHub login) nebo jiný návrh uživatelského jména.
    username_hint: str | None
    # Přístupový token a jeho oprávnění (ukládá se jen u GitHubu – připojený GitHub).
    access_token: str | None = None
    scope: str | None = None


class OAuthProviderError(Exception):
    """Poskytovatel odmítl kód, neodpověděl nebo vrátil nečekaná data."""


class OAuthProvider(ABC):
    id: str
    scope: str

    def __init__(self, client_id: str, client_secret: str, http: httpx.Client) -> None:
        self.client_id = client_id
        self.client_secret = client_secret
        self.http = http

    @property
    def name(self) -> str:
        return PROVIDER_NAMES[self.id]

    @abstractmethod
    def authorize_url(self, *, redirect_uri: str, state: str, code_challenge: str) -> str:
        """Adresa přihlášení u poskytovatele."""

    @abstractmethod
    def fetch_identity(self, *, code: str, redirect_uri: str, code_verifier: str) -> OAuthIdentity:
        """Vymění kód za token a načte identitu uživatele."""

    def _request(self, method: str, url: str, **kwargs: Any) -> Any:
        try:
            response = self.http.request(method, url, **kwargs)
        except httpx.HTTPError as exc:
            raise OAuthProviderError(f"{self.name} neodpovídá") from exc
        if response.status_code >= 400:
            raise OAuthProviderError(f"{self.name} vrátil chybu {response.status_code}")
        try:
            return response.json()
        except ValueError as exc:
            raise OAuthProviderError(f"{self.name} vrátil neplatnou odpověď") from exc

    def _access_token(self, data: Any) -> tuple[str, str | None]:
        """Token a jeho oprávnění z odpovědi poskytovatele."""
        token = data.get("access_token") if isinstance(data, dict) else None
        if not isinstance(token, str) or not token:
            # Např. {"error": "bad_verification_code"} – kód vypršel nebo už byl použit.
            raise OAuthProviderError(f"{self.name} nevydal přístupový token")
        scope = data.get("scope")
        return token, scope if isinstance(scope, str) else None


class GitHubOAuth(OAuthProvider):
    """Přihlášení přes GitHub (OAuth App)."""

    id = "github"
    scope = "read:user user:email"
    AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
    TOKEN_URL = "https://github.com/login/oauth/access_token"
    API_URL = "https://api.github.com"

    def authorize_url(self, *, redirect_uri: str, state: str, code_challenge: str) -> str:
        params = {
            "client_id": self.client_id,
            "redirect_uri": redirect_uri,
            "scope": self.scope,
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
            "allow_signup": "true",
        }
        return f"{self.AUTHORIZE_URL}?{urlencode(params)}"

    def fetch_identity(self, *, code: str, redirect_uri: str, code_verifier: str) -> OAuthIdentity:
        token, scope = self._access_token(
            self._request(
                "POST",
                self.TOKEN_URL,
                data={
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "code": code,
                    "redirect_uri": redirect_uri,
                    "code_verifier": code_verifier,
                },
                headers={"Accept": "application/json"},
            )
        )
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
        user = self._request("GET", f"{self.API_URL}/user", headers=headers)
        emails = self._request("GET", f"{self.API_URL}/user/emails", headers=headers)
        try:
            user_id, login = str(user["id"]), user.get("login")
            verified = [item for item in emails if item.get("verified")]
        except (KeyError, TypeError, AttributeError) as exc:
            raise OAuthProviderError("GitHub vrátil nečekaná data") from exc
        # Přednost má hlavní ověřený e-mail, jinak jakýkoli ověřený.
        verified.sort(key=lambda item: not item.get("primary"))
        email = verified[0].get("email") if verified else None
        return OAuthIdentity(
            provider=self.id,
            provider_user_id=user_id,
            email=email,
            email_verified=email is not None,
            username_hint=login,
            access_token=token,
            scope=scope,
        )


class GoogleOAuth(OAuthProvider):
    """Přihlášení přes Google (OpenID Connect)."""

    id = "google"
    scope = "openid email profile"
    AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
    TOKEN_URL = "https://oauth2.googleapis.com/token"
    USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"

    def authorize_url(self, *, redirect_uri: str, state: str, code_challenge: str) -> str:
        params = {
            "client_id": self.client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": self.scope,
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
            "prompt": "select_account",
        }
        return f"{self.AUTHORIZE_URL}?{urlencode(params)}"

    def fetch_identity(self, *, code: str, redirect_uri: str, code_verifier: str) -> OAuthIdentity:
        token, _ = self._access_token(
            self._request(
                "POST",
                self.TOKEN_URL,
                data={
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "code": code,
                    "redirect_uri": redirect_uri,
                    "grant_type": "authorization_code",
                    "code_verifier": code_verifier,
                },
            )
        )
        info = self._request("GET", self.USERINFO_URL, headers={"Authorization": f"Bearer {token}"})
        try:
            subject = str(info["sub"])
        except (KeyError, TypeError) as exc:
            raise OAuthProviderError("Google vrátil nečekaná data") from exc
        email = info.get("email")
        return OAuthIdentity(
            provider=self.id,
            provider_user_id=subject,
            email=email,
            email_verified=bool(email) and info.get("email_verified") is True,
            username_hint=email.split("@")[0] if email else info.get("name"),
        )


FAKE_CODE = "falesny-kod"


class FakeOAuth(OAuthProvider):
    """Falešný poskytovatel pro end-to-end testy (OAUTH_FAKE=true).

    Místo stránky GitHubu/Googlu vrátí uživatele rovnou na callback s pevným kódem a
    „přihlásí“ vždy stejného ukázkového uživatele.
    """

    def __init__(self, provider_id: str, http: httpx.Client) -> None:
        super().__init__("falesny-klient", "", http)
        self.id = provider_id

    def authorize_url(self, *, redirect_uri: str, state: str, code_challenge: str) -> str:
        return f"{redirect_uri}?{urlencode({'code': FAKE_CODE, 'state': state})}"

    def fetch_identity(self, *, code: str, redirect_uri: str, code_verifier: str) -> OAuthIdentity:
        if code != FAKE_CODE:
            raise OAuthProviderError("Neplatný kód")
        # Token má smysl jen s falešným GitHubem (GITHUB_FAKE) – skutečný GitHub by ho odmítl.
        token = "falesny-token" if self.id == "github" and get_settings().github_fake else None
        return OAuthIdentity(
            provider=self.id,
            provider_user_id=f"falesny-{self.id}-1",
            email=f"{self.id}.uzivatel@example.cz",
            email_verified=True,
            username_hint=f"{self.id}-uzivatel",
            access_token=token,
            scope="read:user,user:email" if token else None,
        )


_PROVIDER_CLASSES: dict[str, type[OAuthProvider]] = {"github": GitHubOAuth, "google": GoogleOAuth}


def _credentials(provider_id: str, settings: Settings) -> tuple[str, str] | None:
    client_id = getattr(settings, f"{provider_id}_oauth_client_id", None)
    secret = getattr(settings, f"{provider_id}_oauth_client_secret", None)
    return (client_id, secret) if client_id and secret else None


def available_providers(settings: Settings | None = None) -> list[str]:
    """Poskytovatelé, přes které se lze přihlásit (mají nastavené klíče, nebo jsou falešní)."""
    settings = settings or get_settings()
    if settings.oauth_fake:
        return list(PROVIDER_NAMES)
    return [provider for provider in PROVIDER_NAMES if _credentials(provider, settings)]


def build_provider(
    provider_id: str, http: httpx.Client, settings: Settings | None = None
) -> OAuthProvider | None:
    """Poskytovatel podle ID, nebo None, pokud není dostupný."""
    settings = settings or get_settings()
    if provider_id not in available_providers(settings):
        return None
    if settings.oauth_fake:
        return FakeOAuth(provider_id, http)
    client_id, secret = _credentials(provider_id, settings)  # type: ignore[misc]
    return _PROVIDER_CLASSES[provider_id](client_id, secret, http)


def get_oauth_http() -> Iterator[httpx.Client]:
    """FastAPI dependency – HTTP klient pro komunikaci s poskytovateli."""
    with httpx.Client(timeout=get_settings().github_timeout_seconds) as http:
        yield http
