"""Klient GitHub REST API – načtení informací o veřejném repozitáři.

Chyby GitHubu se převádějí na chyby aplikace s jednotným formátem:

- repozitář neexistuje nebo je soukromý  → 404 repository_not_found
- větev v repozitáři neexistuje           → 404 branch_not_found
- vyčerpaný limit požadavků na GitHub    → 503 github_rate_limited
- GitHub neodpovídá / vrátí chybu 5xx    → 502 github_unavailable
"""

import base64
import binascii
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote

import httpx

from app.core.config import get_settings
from app.core.errors import AppError, NotFoundError
from app.modules.projects.url_parser import RepoRef

USER_AGENT = "dev-environment-share"
API_VERSION = "2022-11-28"


class RepositoryNotFoundError(NotFoundError):
    code = "repository_not_found"
    message = "Repozitář neexistuje nebo není veřejný."


class BranchNotFoundError(NotFoundError):
    code = "branch_not_found"
    message = "Tato větev v repozitáři neexistuje."


class GitHubTokenRejectedError(AppError):
    """GitHub odmítl token (uživatel ho zrušil nebo odinstaloval aplikaci)."""

    status_code = 409
    code = "github_reconnect_required"
    message = "Připojení ke GitHubu přestalo platit. Připojte GitHub znovu na stránce Můj účet."


class GitHubRateLimitError(AppError):
    status_code = 503
    code = "github_rate_limited"
    message = "GitHub dočasně omezil počet požadavků. Zkuste to prosím za chvíli."


class GitHubUnavailableError(AppError):
    status_code = 502
    code = "github_unavailable"
    message = "GitHub je momentálně nedostupný. Zkuste to prosím později."


@dataclass(frozen=True)
class TreeEntry:
    """Položka stromu repozitáře: soubor (blob) nebo složka (tree)."""

    path: str
    type: str
    sha: str
    size: int | None = None


@dataclass(frozen=True)
class RepoTree:
    entries: list[TreeEntry] = field(default_factory=list)
    # GitHub vrací nejvýše ~100 000 položek; u větších repozitářů je strom neúplný.
    truncated: bool = False


@dataclass(frozen=True)
class CommitInfo:
    """Poslední commit větve – podle něj se pozná, ze které verze kódu je projekt načtený."""

    sha: str
    # První řádek zprávy commitu (nadpis).
    message: str
    author: str | None
    date: datetime | None


@dataclass(frozen=True)
class RateLimit:
    """Limit požadavků na GitHub API pro token (nebo IP adresu bez tokenu)."""

    limit: int
    remaining: int
    reset_at: datetime


@dataclass(frozen=True)
class UserRepository:
    """Veřejný repozitář připojeného uživatele."""

    full_name: str
    html_url: str
    description: str | None
    language: str | None
    stars: int
    updated_at: datetime | None
    fork: bool


@dataclass(frozen=True)
class BranchInfo:
    name: str
    # SHA posledního commitu větve.
    sha: str


# Značky pro odpovědi GitHubu, které nejsou chybou (viz get_commit).
_EMPTY_REPOSITORY = object()
_MISSING_BRANCH = object()

# Nejvýše tolik větví se načte (jedna stránka odpovědi GitHubu).
MAX_BRANCHES = 100
MAX_COMMIT_MESSAGE = 500


@dataclass(frozen=True)
class RepoMetadata:
    """Informace o repozitáři, které aplikace ukládá k projektu."""

    owner: str
    name: str
    html_url: str
    description: str | None
    primary_language: str | None
    license_spdx: str | None
    stars: int
    default_branch: str
    archived: bool

    @property
    def ref(self) -> RepoRef:
        return RepoRef(owner=self.owner, name=self.name)


def _license_id(data: dict) -> str | None:
    """SPDX identifikátor licence (např. MIT). NOASSERTION = GitHub licenci nerozpoznal."""
    license_info = data.get("license") or {}
    spdx = license_info.get("spdx_id")
    return None if not spdx or spdx == "NOASSERTION" else spdx


def _rate_limit_details(response: httpx.Response) -> dict | None:
    reset = response.headers.get("x-ratelimit-reset")
    if not reset or not reset.isdigit():
        return None
    return {"retry_at": datetime.fromtimestamp(int(reset), tz=UTC).isoformat()}


def _is_rate_limited(response: httpx.Response) -> bool:
    if response.status_code == 429:
        return True
    return response.status_code == 403 and response.headers.get("x-ratelimit-remaining") == "0"


class GitHubClient:
    """Tenká vrstva nad GitHub REST API."""

    def __init__(self, http: httpx.Client) -> None:
        self._http = http

    def _request(
        self,
        path: str,
        params: dict | None = None,
        empty_statuses: frozenset[int] = frozenset(),
        status_results: dict[int, Any] | None = None,
    ) -> Any:
        """GET na GitHub API.

        Pro stavové kódy v empty_statuses vrátí None, v status_results zadanou hodnotu
        (místo chyby).
        """
        try:
            response = self._http.get(path, params=params)
        except httpx.TimeoutException as exc:
            raise GitHubUnavailableError(
                "GitHub neodpověděl včas. Zkuste to prosím znovu."
            ) from exc
        except httpx.HTTPError as exc:
            raise GitHubUnavailableError() from exc

        if response.status_code in empty_statuses:
            return None
        if status_results and response.status_code in status_results:
            return status_results[response.status_code]
        if response.status_code == 401:
            raise GitHubTokenRejectedError()
        if _is_rate_limited(response):
            raise GitHubRateLimitError(details=_rate_limit_details(response))
        # 403 bez vyčerpaného limitu a 451 = repozitář je zablokovaný (např. DMCA).
        if response.status_code in {403, 404, 451}:
            raise RepositoryNotFoundError()
        if response.status_code >= 400:
            raise GitHubUnavailableError()

        try:
            return response.json()
        except ValueError as exc:
            raise GitHubUnavailableError() from exc

    def _get(
        self, path: str, params: dict | None = None, empty_statuses: frozenset[int] = frozenset()
    ) -> dict | None:
        """GET, který má vrátit objekt (JSON slovník)."""
        data = self._request(path, params, empty_statuses)
        if data is not None and not isinstance(data, dict):
            raise GitHubUnavailableError()
        return data

    def get_repository(self, ref: RepoRef) -> RepoMetadata:
        """Načte metadata veřejného repozitáře. Soukromý repozitář se bere jako neexistující."""
        data = self._get(f"/repos/{ref.owner}/{ref.name}") or {}
        if data.get("private") or data.get("visibility", "public") != "public":
            raise RepositoryNotFoundError()

        try:
            return RepoMetadata(
                # Jméno z GitHubu má správnou velikost písmen a platí i po přejmenování.
                owner=data["owner"]["login"],
                name=data["name"],
                html_url=data["html_url"],
                description=data.get("description") or None,
                primary_language=data.get("language"),
                license_spdx=_license_id(data),
                stars=int(data.get("stargazers_count") or 0),
                default_branch=data["default_branch"],
                archived=bool(data.get("archived")),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise GitHubUnavailableError() from exc

    def get_commit(self, ref: RepoRef, branch: str) -> CommitInfo | None:
        """Poslední commit větve. Prázdný repozitář (bez commitů) vrátí None."""
        # 409 = prázdný repozitář, 422 = taková větev (ani commit) neexistuje.
        data = self._request(
            f"/repos/{ref.owner}/{ref.name}/commits/{quote(branch, safe='')}",
            status_results={409: _EMPTY_REPOSITORY, 422: _MISSING_BRANCH},
        )
        if data is _EMPTY_REPOSITORY:
            return None
        if data is _MISSING_BRANCH:
            raise BranchNotFoundError()
        try:
            commit = data["commit"]
            author = commit.get("author") or {}
            date = author.get("date")
            return CommitInfo(
                sha=data["sha"],
                message=(commit.get("message") or "").split("\n", 1)[0][:MAX_COMMIT_MESSAGE],
                author=author.get("name") or None,
                date=datetime.fromisoformat(date) if date else None,
            )
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise GitHubUnavailableError() from exc

    def get_branches(self, ref: RepoRef) -> list[BranchInfo]:
        """Větve repozitáře (nejvýše MAX_BRANCHES) seřazené podle názvu."""
        data = self._request(
            f"/repos/{ref.owner}/{ref.name}/branches", params={"per_page": MAX_BRANCHES}
        )
        if not isinstance(data, list):
            raise GitHubUnavailableError()
        try:
            branches = [BranchInfo(name=item["name"], sha=item["commit"]["sha"]) for item in data]
        except (KeyError, TypeError) as exc:
            raise GitHubUnavailableError() from exc
        return sorted(branches, key=lambda branch: branch.name.lower())

    def get_rate_limit(self) -> RateLimit:
        """Kolik požadavků zbývá (dotaz se do limitu nepočítá)."""
        data = self._get("/rate_limit") or {}
        try:
            core = data["resources"]["core"]
            return RateLimit(
                limit=int(core["limit"]),
                remaining=int(core["remaining"]),
                reset_at=datetime.fromtimestamp(int(core["reset"]), tz=UTC),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise GitHubUnavailableError() from exc

    def list_user_repositories(self) -> list[UserRepository]:
        """Veřejné repozitáře přihlášeného uživatele (podle tokenu), naposledy změněné první."""
        data = self._request(
            "/user/repos",
            params={
                "visibility": "public",
                "affiliation": "owner,collaborator,organization_member",
                "sort": "pushed",
                "per_page": 100,
            },
        )
        if not isinstance(data, list):
            raise GitHubUnavailableError()
        try:
            return [
                UserRepository(
                    full_name=item["full_name"],
                    html_url=item["html_url"],
                    description=item.get("description") or None,
                    language=item.get("language"),
                    stars=int(item.get("stargazers_count") or 0),
                    updated_at=datetime.fromisoformat(item["pushed_at"])
                    if item.get("pushed_at")
                    else None,
                    fork=bool(item.get("fork")),
                )
                for item in data
                if not item.get("private")
            ]
        except (KeyError, TypeError, ValueError) as exc:
            raise GitHubUnavailableError() from exc

    def get_tree(self, ref: RepoRef, commit: str) -> RepoTree:
        """Celý strom souborů commitu nebo větve (rekurzivně).

        Prázdný repozitář nebo neexistující větev vrátí prázdný strom.
        """
        # 409 = prázdný repozitář bez commitů, 404 = větev neexistuje.
        data = self._get(
            f"/repos/{ref.owner}/{ref.name}/git/trees/{quote(commit, safe='')}",
            params={"recursive": "1"},
            empty_statuses=frozenset({404, 409}),
        )
        if data is None:
            return RepoTree()
        try:
            entries = [
                TreeEntry(
                    path=item["path"],
                    type=item["type"],
                    sha=item["sha"],
                    size=item.get("size"),
                )
                for item in data["tree"]
            ]
        except (KeyError, TypeError) as exc:
            raise GitHubUnavailableError() from exc
        return RepoTree(entries=entries, truncated=bool(data.get("truncated")))

    def get_blob(self, ref: RepoRef, sha: str) -> bytes:
        """Obsah souboru podle jeho SHA (z položky stromu)."""
        data = self._get(f"/repos/{ref.owner}/{ref.name}/git/blobs/{quote(sha, safe='')}") or {}
        if data.get("encoding") != "base64":
            raise GitHubUnavailableError()
        try:
            return base64.b64decode(data.get("content", ""), validate=False)
        except (binascii.Error, TypeError) as exc:
            raise GitHubUnavailableError() from exc


def create_http_client(token: str | None = None) -> httpx.Client:
    """HTTP klient s adresou, hlavičkami a timeoutem podle konfigurace.

    token = přístupový token uživatele (připojený GitHub); jinak se použije serverový
    GITHUB_TOKEN, a když ani ten není, jde se na GitHub bez tokenu (limit 60/h).
    """
    settings = get_settings()
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": API_VERSION,
        "User-Agent": USER_AGENT,
    }
    token = token or settings.github_token
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return httpx.Client(
        base_url=settings.github_api_url,
        headers=headers,
        timeout=settings.github_timeout_seconds,
        # Přejmenovaný repozitář vrací 301 na novou adresu.
        follow_redirects=True,
    )


def get_github_client() -> Iterator[GitHubClient]:
    """FastAPI dependency – klient pro jeden požadavek, po něm se spojení zavře.

    S GITHUB_FAKE=true vrací falešný GitHub pro end-to-end testy.
    """
    if get_settings().github_fake:
        from app.modules.projects.github_fake import FakeGitHubClient

        yield FakeGitHubClient()  # type: ignore[misc]
        return
    with create_http_client() as http:
        yield GitHubClient(http)
