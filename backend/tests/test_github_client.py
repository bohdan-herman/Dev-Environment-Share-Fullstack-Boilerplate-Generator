"""Testy klienta GitHub API. GitHub je mockovaný (respx) – testy nejdou do sítě."""

from collections.abc import Iterator
from datetime import UTC, datetime

import httpx
import pytest
import respx

from app.core.config import get_settings
from app.modules.projects.github_client import (
    BranchInfo,
    BranchNotFoundError,
    CommitInfo,
    GitHubClient,
    GitHubRateLimitError,
    GitHubUnavailableError,
    RepoMetadata,
    RepositoryNotFoundError,
    create_http_client,
)
from app.modules.projects.url_parser import RepoRef

API = "https://api.github.com"
REF = RepoRef(owner="fastapi", name="fastapi")
REPO_PATH = "/repos/fastapi/fastapi"


def repo_json(**overrides) -> dict:
    """Zkrácená odpověď GitHubu na GET /repos/{owner}/{repo}."""
    data = {
        "name": "fastapi",
        "owner": {"login": "fastapi"},
        "html_url": "https://github.com/fastapi/fastapi",
        "description": "FastAPI framework, high performance",
        "language": "Python",
        "license": {"key": "mit", "spdx_id": "MIT", "name": "MIT License"},
        "stargazers_count": 105000,
        "default_branch": "master",
        "private": False,
        "visibility": "public",
        "archived": False,
    }
    data.update(overrides)
    return data


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch) -> Iterator[respx.MockRouter]:
    """Mock GitHub API. Nenamockovaný požadavek test shodí (nikdy nejde do sítě)."""
    monkeypatch.setattr(get_settings(), "github_token", None)
    with respx.mock(base_url=API, assert_all_called=False) as router:
        yield router


@pytest.fixture
def github(api: respx.MockRouter) -> Iterator[GitHubClient]:
    with create_http_client() as http:
        yield GitHubClient(http)


# --- Úspěšné načtení ---------------------------------------------------------


def test_returns_repository_metadata(api: respx.MockRouter, github: GitHubClient) -> None:
    api.get(REPO_PATH).respond(200, json=repo_json())

    metadata = github.get_repository(REF)

    assert metadata == RepoMetadata(
        owner="fastapi",
        name="fastapi",
        html_url="https://github.com/fastapi/fastapi",
        description="FastAPI framework, high performance",
        primary_language="Python",
        license_spdx="MIT",
        stars=105000,
        default_branch="master",
        archived=False,
    )
    assert metadata.ref == REF


def test_uses_names_from_github_with_correct_case(
    api: respx.MockRouter, github: GitHubClient
) -> None:
    api.get("/repos/FASTAPI/FastAPI").respond(200, json=repo_json())

    metadata = github.get_repository(RepoRef(owner="FASTAPI", name="FastAPI"))

    assert (metadata.owner, metadata.name) == ("fastapi", "fastapi")


@pytest.mark.parametrize(
    ("license_info", "expected"),
    [
        (None, None),
        ({"key": "other", "spdx_id": "NOASSERTION"}, None),
        ({"key": "apache-2.0", "spdx_id": "Apache-2.0"}, "Apache-2.0"),
    ],
    ids=["bez-licence", "nerozpoznana", "apache"],
)
def test_license(api: respx.MockRouter, github: GitHubClient, license_info, expected) -> None:
    api.get(REPO_PATH).respond(200, json=repo_json(license=license_info))

    assert github.get_repository(REF).license_spdx == expected


def test_missing_optional_fields(api: respx.MockRouter, github: GitHubClient) -> None:
    api.get(REPO_PATH).respond(
        200, json=repo_json(description="", language=None, stargazers_count=None)
    )

    metadata = github.get_repository(REF)

    assert metadata.description is None
    assert metadata.primary_language is None
    assert metadata.stars == 0


def test_follows_redirect_of_renamed_repository(
    api: respx.MockRouter, github: GitHubClient
) -> None:
    api.get("/repos/stary/nazev").respond(301, headers={"Location": f"{API}/repositories/1"})
    api.get("/repositories/1").respond(200, json=repo_json())

    metadata = github.get_repository(RepoRef(owner="stary", name="nazev"))

    assert metadata.ref.full_name == "fastapi/fastapi"


# --- Hlavičky a konfigurace --------------------------------------------------


def test_sends_github_headers_without_token(api: respx.MockRouter, github: GitHubClient) -> None:
    route = api.get(REPO_PATH).respond(200, json=repo_json())

    github.get_repository(REF)

    headers = route.calls.last.request.headers
    assert headers["Accept"] == "application/vnd.github+json"
    assert headers["X-GitHub-Api-Version"] == "2022-11-28"
    assert headers["User-Agent"] == "dev-environment-share"
    assert "Authorization" not in headers


def test_sends_token_when_configured(
    api: respx.MockRouter, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "github_token", "ghp_testovaci")
    route = api.get(REPO_PATH).respond(200, json=repo_json())

    with create_http_client() as http:
        GitHubClient(http).get_repository(REF)

    assert route.calls.last.request.headers["Authorization"] == "Bearer ghp_testovaci"


def test_empty_token_is_not_sent(api: respx.MockRouter, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "github_token", "")
    route = api.get(REPO_PATH).respond(200, json=repo_json())

    with create_http_client() as http:
        GitHubClient(http).get_repository(REF)

    assert "Authorization" not in route.calls.last.request.headers


def test_uses_configured_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "github_timeout_seconds", 3.5)

    with create_http_client() as http:
        assert http.timeout.read == 3.5


# --- Repozitář neexistuje nebo není veřejný ------------------------------------


@pytest.mark.parametrize("status", [404, 451])
def test_not_found(api: respx.MockRouter, github: GitHubClient, status: int) -> None:
    api.get(REPO_PATH).respond(status, json={"message": "Not Found"})

    with pytest.raises(RepositoryNotFoundError) as error:
        github.get_repository(REF)

    assert error.value.status_code == 404
    assert error.value.code == "repository_not_found"


@pytest.mark.parametrize(
    "overrides", [{"private": True}, {"visibility": "private"}, {"visibility": "internal"}]
)
def test_private_repository_is_treated_as_not_found(
    api: respx.MockRouter, github: GitHubClient, overrides: dict
) -> None:
    api.get(REPO_PATH).respond(200, json=repo_json(**overrides))

    with pytest.raises(RepositoryNotFoundError):
        github.get_repository(REF)


def test_blocked_repository_403_is_not_found(api: respx.MockRouter, github: GitHubClient) -> None:
    api.get(REPO_PATH).respond(
        403, json={"message": "Repository access blocked"}, headers={"x-ratelimit-remaining": "42"}
    )

    with pytest.raises(RepositoryNotFoundError):
        github.get_repository(REF)


# --- Limit požadavků -----------------------------------------------------------


def test_rate_limit_403(api: respx.MockRouter, github: GitHubClient) -> None:
    api.get(REPO_PATH).respond(
        403,
        json={"message": "API rate limit exceeded"},
        headers={"x-ratelimit-remaining": "0", "x-ratelimit-reset": "1795000000"},
    )

    with pytest.raises(GitHubRateLimitError) as error:
        github.get_repository(REF)

    assert error.value.status_code == 503
    assert error.value.details == {"retry_at": "2026-11-18T11:06:40+00:00"}


def test_rate_limit_429(api: respx.MockRouter, github: GitHubClient) -> None:
    api.get(REPO_PATH).respond(429, json={"message": "secondary rate limit"})

    with pytest.raises(GitHubRateLimitError) as error:
        github.get_repository(REF)

    assert error.value.details is None


# --- GitHub nedostupný ---------------------------------------------------------


@pytest.mark.parametrize("status", [500, 502, 503, 400, 422])
def test_server_errors(api: respx.MockRouter, github: GitHubClient, status: int) -> None:
    api.get(REPO_PATH).respond(status)

    with pytest.raises(GitHubUnavailableError) as error:
        github.get_repository(REF)

    assert error.value.status_code == 502


@pytest.mark.parametrize(
    "exception",
    [
        httpx.ConnectTimeout("timeout"),
        httpx.ReadTimeout("timeout"),
        httpx.ConnectError("dns"),
        httpx.RemoteProtocolError("reset"),
    ],
)
def test_network_errors(api: respx.MockRouter, github: GitHubClient, exception: Exception) -> None:
    api.get(REPO_PATH).mock(side_effect=exception)

    with pytest.raises(GitHubUnavailableError):
        github.get_repository(REF)


def test_timeout_has_specific_message(api: respx.MockRouter, github: GitHubClient) -> None:
    api.get(REPO_PATH).mock(side_effect=httpx.ReadTimeout("timeout"))

    with pytest.raises(GitHubUnavailableError, match="neodpověděl včas"):
        github.get_repository(REF)


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, text="<html>není json</html>"),
        httpx.Response(200, json=["seznam", "místo", "objektu"]),
        httpx.Response(200, json={"name": "chybí ostatní pole"}),
    ],
    ids=["html", "seznam", "neuplne"],
)
def test_unexpected_response(
    api: respx.MockRouter, github: GitHubClient, response: httpx.Response
) -> None:
    api.get(REPO_PATH).mock(return_value=response)

    with pytest.raises(GitHubUnavailableError):
        github.get_repository(REF)


# --- Commit a větve --------------------------------------------------------------

SHA = "3f2a9c1e7b4d5a6f8e9d0c1b2a3f4e5d6c7b8a90"


def commit_json(**commit_overrides) -> dict:
    """Zkrácená odpověď GitHubu na GET /repos/{owner}/{repo}/commits/{ref}."""
    commit = {
        "message": "Oprava chyby v routeru\n\nPodrobný popis změny.",
        "author": {"name": "Sebastián Ramírez", "date": "2026-11-30T18:45:12Z"},
    }
    commit.update(commit_overrides)
    return {"sha": SHA, "commit": commit}


def test_returns_last_commit_of_branch(api: respx.MockRouter, github: GitHubClient) -> None:
    api.get(f"{REPO_PATH}/commits/master").respond(200, json=commit_json())

    commit = github.get_commit(REF, "master")

    assert commit == CommitInfo(
        sha=SHA,
        message="Oprava chyby v routeru",
        author="Sebastián Ramírez",
        date=datetime(2026, 11, 30, 18, 45, 12, tzinfo=UTC),
    )


def test_commit_without_author_and_with_long_message(
    api: respx.MockRouter, github: GitHubClient
) -> None:
    api.get(f"{REPO_PATH}/commits/master").respond(
        200, json=commit_json(message="x" * 900, author=None)
    )

    commit = github.get_commit(REF, "master")

    assert commit is not None
    assert len(commit.message) == 500
    assert commit.author is None
    assert commit.date is None


def test_commit_of_branch_with_slash_is_encoded(
    api: respx.MockRouter, github: GitHubClient
) -> None:
    route = api.get(f"{REPO_PATH}/commits/release%2F1.0").respond(200, json=commit_json())

    github.get_commit(REF, "release/1.0")

    assert route.called


def test_empty_repository_has_no_commit(api: respx.MockRouter, github: GitHubClient) -> None:
    api.get(f"{REPO_PATH}/commits/main").respond(409, json={"message": "Git Repository is empty."})

    assert github.get_commit(REF, "main") is None


def test_unknown_branch(api: respx.MockRouter, github: GitHubClient) -> None:
    api.get(f"{REPO_PATH}/commits/neni").respond(422, json={"message": "No commit found"})

    with pytest.raises(BranchNotFoundError) as error:
        github.get_commit(REF, "neni")

    assert error.value.status_code == 404
    assert error.value.code == "branch_not_found"


def test_commit_of_unknown_repository(api: respx.MockRouter, github: GitHubClient) -> None:
    api.get(f"{REPO_PATH}/commits/main").respond(404)

    with pytest.raises(RepositoryNotFoundError):
        github.get_commit(REF, "main")


@pytest.mark.parametrize("body", [{"sha": SHA}, {"commit": {}}, ["seznam"]])
def test_unexpected_commit_response(
    api: respx.MockRouter, github: GitHubClient, body: object
) -> None:
    api.get(f"{REPO_PATH}/commits/main").respond(200, json=body)

    with pytest.raises(GitHubUnavailableError):
        github.get_commit(REF, "main")


def test_returns_branches_sorted_by_name(api: respx.MockRouter, github: GitHubClient) -> None:
    route = api.get(f"{REPO_PATH}/branches").respond(
        200,
        json=[
            {"name": "master", "commit": {"sha": "m" * 40}},
            {"name": "Docs", "commit": {"sha": "d" * 40}},
            {"name": "beta", "commit": {"sha": "b" * 40}},
        ],
    )

    branches = github.get_branches(REF)

    assert [branch.name for branch in branches] == ["beta", "Docs", "master"]
    assert branches[2] == BranchInfo(name="master", sha="m" * 40)
    assert route.calls.last.request.url.params["per_page"] == "100"


def test_empty_repository_has_no_branches(api: respx.MockRouter, github: GitHubClient) -> None:
    api.get(f"{REPO_PATH}/branches").respond(200, json=[])

    assert github.get_branches(REF) == []


@pytest.mark.parametrize("body", [{"name": "main"}, [{"name": "main"}], [{"commit": {}}]])
def test_unexpected_branches_response(
    api: respx.MockRouter, github: GitHubClient, body: object
) -> None:
    api.get(f"{REPO_PATH}/branches").respond(200, json=body)

    with pytest.raises(GitHubUnavailableError):
        github.get_branches(REF)


def test_tree_can_be_read_by_commit_sha(api: respx.MockRouter, github: GitHubClient) -> None:
    route = api.get(f"{REPO_PATH}/git/trees/{SHA}").respond(200, json={"tree": []})

    github.get_tree(REF, SHA)

    assert route.called
