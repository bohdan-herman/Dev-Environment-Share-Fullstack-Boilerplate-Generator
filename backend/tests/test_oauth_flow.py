"""Testy ochrany průběhu přihlášení OAuth (state, PKCE, návratová adresa)."""

import base64
import hashlib
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.core.config import get_settings
from app.modules.oauth.flow import (
    DEFAULT_NEXT,
    OAuthFlow,
    code_challenge,
    decode_flow,
    encode_flow,
    new_flow,
    safe_next,
)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("/projects/123", "/projects/123"),
        ("/projects?x=1", "/projects?x=1"),
        (None, DEFAULT_NEXT),
        ("", DEFAULT_NEXT),
        ("https://zly-web.cz", DEFAULT_NEXT),
        ("//zly-web.cz", DEFAULT_NEXT),
        ("/\\zly-web.cz", DEFAULT_NEXT),
        ("projects", DEFAULT_NEXT),
    ],
)
def test_next_stays_inside_app(value: str | None, expected: str) -> None:
    assert safe_next(value) == expected


def test_pkce_challenge_is_base64url_sha256() -> None:
    verifier = new_flow("github", None).code_verifier
    challenge = code_challenge(verifier)

    expected = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
    assert challenge == expected.rstrip(b"=").decode()
    assert "=" not in challenge
    assert len(challenge) == 43


def test_each_flow_has_new_secrets() -> None:
    first, second = new_flow("github", "/x"), new_flow("github", "/x")

    assert first.state != second.state
    assert first.code_verifier != second.code_verifier
    assert len(first.state) >= 32


def test_flow_survives_cookie_round_trip() -> None:
    flow = OAuthFlow(provider="google", state="s", code_verifier="v", next="/projects/1")

    assert decode_flow(encode_flow(flow)) == flow


@pytest.mark.parametrize(
    "token",
    [
        None,
        "",
        "neni-to-jwt",
        jwt.encode({"typ": "oauth_flow", "provider": "github"}, "cizi-klic", algorithm="HS256"),
    ],
)
def test_invalid_cookie_is_rejected(token: str | None) -> None:
    assert decode_flow(token) is None


def test_expired_flow_is_rejected() -> None:
    flow = OAuthFlow(provider="github", state="s", code_verifier="v", next="/")
    old = encode_flow(flow, now=datetime.now(UTC) - timedelta(minutes=11))

    assert decode_flow(old) is None


def test_access_token_cannot_be_used_as_flow() -> None:
    settings = get_settings()
    token = jwt.encode(
        {"typ": "access", "provider": "github", "state": "s", "verifier": "v"},
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )

    assert decode_flow(token) is None
