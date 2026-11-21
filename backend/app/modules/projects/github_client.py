"""Klient GitHub REST API – načtení informací o veřejném repozitáři.

Chyby GitHubu se převádějí na chyby aplikace s jednotným formátem:

- repozitář neexistuje nebo je soukromý  → 404 repository_not_found
- vyčerpaný limit požadavků na GitHub    → 503 github_rate_limited
- GitHub neodpovídá / vrátí chybu 5xx    → 502 github_unavailable
"""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime

import httpx

from app.core.config import get_settings
from app.core.errors import AppError, NotFoundError
from app.modules.projects.url_parser import RepoRef

USER_AGENT = "dev-environment-share"
API_VERSION = "2022-11-28"


class RepositoryNotFoundError(NotFoundError):
    code = "repository_not_found"
    message = "Repozitář neexistuje nebo není veřejný."


class GitHubRateLimitError(AppError):
    status_code = 503
    code = "github_rate_limited"
    message = "GitHub dočasně omezil počet požadavků. Zkuste to prosím za chvíli."


class GitHubUnavailableError(AppError):
    status_code = 502
    code = "github_unavailable"
    message = "GitHub je momentálně nedostupný. Zkuste to prosím později."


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

    def _get(self, path: str) -> dict:
        try:
            response = self._http.get(path)
        except httpx.TimeoutException as exc:
            raise GitHubUnavailableError(
                "GitHub neodpověděl včas. Zkuste to prosím znovu."
            ) from exc
        except httpx.HTTPError as exc:
            raise GitHubUnavailableError() from exc

        if _is_rate_limited(response):
            raise GitHubRateLimitError(details=_rate_limit_details(response))
        # 403 bez vyčerpaného limitu a 451 = repozitář je zablokovaný (např. DMCA).
        if response.status_code in {403, 404, 451}:
            raise RepositoryNotFoundError()
        if response.status_code >= 400:
            raise GitHubUnavailableError()

        try:
            data = response.json()
        except ValueError as exc:
            raise GitHubUnavailableError() from exc
        if not isinstance(data, dict):
            raise GitHubUnavailableError()
        return data

    def get_repository(self, ref: RepoRef) -> RepoMetadata:
        """Načte metadata veřejného repozitáře. Soukromý repozitář se bere jako neexistující."""
        data = self._get(f"/repos/{ref.owner}/{ref.name}")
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


def create_http_client() -> httpx.Client:
    """HTTP klient s adresou, hlavičkami a timeoutem podle konfigurace."""
    settings = get_settings()
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": API_VERSION,
        "User-Agent": USER_AGENT,
    }
    if settings.github_token:
        headers["Authorization"] = f"Bearer {settings.github_token}"
    return httpx.Client(
        base_url=settings.github_api_url,
        headers=headers,
        timeout=settings.github_timeout_seconds,
        # Přejmenovaný repozitář vrací 301 na novou adresu.
        follow_redirects=True,
    )


def get_github_client() -> Iterator[GitHubClient]:
    """FastAPI dependency – klient pro jeden požadavek, po něm se spojení zavře."""
    with create_http_client() as http:
        yield GitHubClient(http)
