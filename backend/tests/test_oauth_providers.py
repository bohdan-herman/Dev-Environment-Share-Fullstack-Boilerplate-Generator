"""Testy poskytovatelů OAuth (GitHub, Google). Jejich API je mockované (respx)."""

from collections.abc import Iterator
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
import respx

from app.core.config import Settings
from app.modules.oauth.providers import (
    FAKE_CODE,
    FakeOAuth,
    GitHubOAuth,
    GoogleOAuth,
    OAuthIdentity,
    OAuthProviderError,
    available_providers,
    build_provider,
)

REDIRECT = "http://localhost:5173/api/auth/oauth/github/callback"


@pytest.fixture
def http() -> Iterator[httpx.Client]:
    with httpx.Client() as client:
        yield client


@pytest.fixture
def api() -> Iterator[respx.MockRouter]:
    with respx.mock(assert_all_called=False) as router:
        yield router


def query(url: str) -> dict[str, str]:
    return {key: values[0] for key, values in parse_qs(urlparse(url).query).items()}


def settings(**values) -> Settings:
    return Settings(_env_file=None, environment="test", **values)


# --- Dostupní poskytovatelé --------------------------------------------------------


def test_no_provider_without_keys() -> None:
    assert available_providers(settings()) == []


def test_provider_needs_both_id_and_secret() -> None:
    config = settings(github_oauth_client_id="id", google_oauth_client_secret="tajne")

    assert available_providers(config) == []


def test_configured_providers() -> None:
    config = settings(github_oauth_client_id="id", github_oauth_client_secret="tajne")

    assert available_providers(config) == ["github"]


def test_fake_mode_offers_both(http: httpx.Client) -> None:
    config = settings(oauth_fake=True)

    assert available_providers(config) == ["github", "google"]
    assert isinstance(build_provider("google", http, config), FakeOAuth)


def test_unknown_or_unconfigured_provider(http: httpx.Client) -> None:
    assert build_provider("github", http, settings()) is None
    assert build_provider("facebook", http, settings(oauth_fake=True)) is None


# --- GitHub ----------------------------------------------------------------------


def github(http: httpx.Client) -> GitHubOAuth:
    return GitHubOAuth("klient-id", "klient-tajemstvi", http)


def test_github_authorize_url(http: httpx.Client) -> None:
    url = github(http).authorize_url(redirect_uri=REDIRECT, state="s1", code_challenge="c1")

    assert url.startswith("https://github.com/login/oauth/authorize?")
    assert query(url) == {
        "client_id": "klient-id",
        "redirect_uri": REDIRECT,
        "scope": "read:user user:email",
        "state": "s1",
        "code_challenge": "c1",
        "code_challenge_method": "S256",
        "allow_signup": "true",
    }


def mock_github(
    api: respx.MockRouter, emails: list[dict], token: dict | None = None
) -> respx.Route:
    route = api.post("https://github.com/login/oauth/access_token").respond(
        200, json=token or {"access_token": "gho_token", "token_type": "bearer"}
    )
    api.get("https://api.github.com/user").respond(
        200, json={"id": 583231, "login": "octocat", "name": "The Octocat"}
    )
    api.get("https://api.github.com/user/emails").respond(200, json=emails)
    return route


def test_github_identity_prefers_primary_verified_email(
    api: respx.MockRouter, http: httpx.Client
) -> None:
    token = mock_github(
        api,
        [
            {"email": "stary@example.cz", "primary": False, "verified": True},
            {"email": "neovereny@example.cz", "primary": False, "verified": False},
            {"email": "octo@example.cz", "primary": True, "verified": True},
        ],
    )

    identity = github(http).fetch_identity(code="kod", redirect_uri=REDIRECT, code_verifier="v")

    assert identity == OAuthIdentity(
        provider="github",
        provider_user_id="583231",
        email="octo@example.cz",
        email_verified=True,
        username_hint="octocat",
        access_token="gho_token",
    )
    sent = parse_qs(token.calls.last.request.content.decode())
    assert sent["code"] == ["kod"]
    assert sent["code_verifier"] == ["v"]
    assert sent["client_secret"] == ["klient-tajemstvi"]


def test_github_without_verified_email(api: respx.MockRouter, http: httpx.Client) -> None:
    mock_github(api, [{"email": "x@example.cz", "primary": True, "verified": False}])

    identity = github(http).fetch_identity(code="kod", redirect_uri=REDIRECT, code_verifier="v")

    assert identity.email is None
    assert identity.email_verified is False


def test_github_rejected_code(api: respx.MockRouter, http: httpx.Client) -> None:
    mock_github(api, [], token={"error": "bad_verification_code"})

    with pytest.raises(OAuthProviderError):
        github(http).fetch_identity(code="stary", redirect_uri=REDIRECT, code_verifier="v")


def test_github_server_error(api: respx.MockRouter, http: httpx.Client) -> None:
    api.post("https://github.com/login/oauth/access_token").respond(502)

    with pytest.raises(OAuthProviderError):
        github(http).fetch_identity(code="kod", redirect_uri=REDIRECT, code_verifier="v")


def test_github_network_error(api: respx.MockRouter, http: httpx.Client) -> None:
    api.post("https://github.com/login/oauth/access_token").mock(
        side_effect=httpx.ConnectError("nedostupné")
    )

    with pytest.raises(OAuthProviderError):
        github(http).fetch_identity(code="kod", redirect_uri=REDIRECT, code_verifier="v")


# --- Google ----------------------------------------------------------------------


def google(http: httpx.Client) -> GoogleOAuth:
    return GoogleOAuth("google-id", "google-tajemstvi", http)


def test_google_authorize_url(http: httpx.Client) -> None:
    url = google(http).authorize_url(redirect_uri=REDIRECT, state="s1", code_challenge="c1")

    params = query(url)
    assert url.startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    assert params["scope"] == "openid email profile"
    assert params["response_type"] == "code"
    assert params["code_challenge_method"] == "S256"


@pytest.mark.parametrize(("verified", "expected"), [(True, True), (False, False)])
def test_google_identity(
    api: respx.MockRouter, http: httpx.Client, verified: bool, expected: bool
) -> None:
    token = api.post("https://oauth2.googleapis.com/token").respond(
        200, json={"access_token": "ya29.token", "id_token": "x"}
    )
    api.get("https://openidconnect.googleapis.com/v1/userinfo").respond(
        200, json={"sub": "1098", "email": "jana.nova@gmail.com", "email_verified": verified}
    )

    identity = google(http).fetch_identity(code="kod", redirect_uri=REDIRECT, code_verifier="v")

    assert identity.provider_user_id == "1098"
    assert identity.email == "jana.nova@gmail.com"
    assert identity.email_verified is expected
    assert identity.username_hint == "jana.nova"
    assert parse_qs(token.calls.last.request.content.decode())["grant_type"] == [
        "authorization_code"
    ]


def test_google_unexpected_userinfo(api: respx.MockRouter, http: httpx.Client) -> None:
    api.post("https://oauth2.googleapis.com/token").respond(200, json={"access_token": "t"})
    api.get("https://openidconnect.googleapis.com/v1/userinfo").respond(200, json={"email": "x"})

    with pytest.raises(OAuthProviderError):
        google(http).fetch_identity(code="kod", redirect_uri=REDIRECT, code_verifier="v")


# --- Falešný poskytovatel ---------------------------------------------------------


def test_fake_provider_returns_to_callback(http: httpx.Client) -> None:
    fake = FakeOAuth("github", http)

    url = fake.authorize_url(redirect_uri=REDIRECT, state="s1", code_challenge="c")
    identity = fake.fetch_identity(code=FAKE_CODE, redirect_uri=REDIRECT, code_verifier="v")

    assert url == f"{REDIRECT}?code={FAKE_CODE}&state=s1"
    assert identity.email == "github.uzivatel@example.cz"
    with pytest.raises(OAuthProviderError):
        fake.fetch_identity(code="jiny", redirect_uri=REDIRECT, code_verifier="v")
