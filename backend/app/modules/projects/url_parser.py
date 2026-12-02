"""Parsování a normalizace odkazu na repozitář na GitHubu.

Uživatel může vložit odkaz v různých tvarech – z adresního řádku prohlížeče,
z tlačítka "Code" na GitHubu nebo odkaz na konkrétní soubor. Parser z něj
vytáhne vlastníka a název repozitáře a vrátí jednotný (kanonický) odkaz:

    https://github.com/fastapi/fastapi/tree/master/docs  →  https://github.com/fastapi/fastapi
    git@github.com:fastapi/fastapi.git                    →  https://github.com/fastapi/fastapi
"""

import re
from dataclasses import dataclass
from urllib.parse import urlsplit

MAX_URL_LENGTH = 500
ALLOWED_HOSTS = {"github.com", "www.github.com"}

# Pravidla GitHubu: vlastník max. 39 znaků (písmena, číslice, pomlčky, ne na začátku/konci),
# repozitář max. 100 znaků (písmena, číslice, . _ -).
OWNER_PATTERN = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")
REPO_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
SSH_PATTERN = re.compile(r"^git@github\.com:(?P<path>.+)$", re.IGNORECASE)
# Schéma bez "//" (např. javascript:, mailto:) – název bez tečky, aby to nebyla doména s portem.
BARE_SCHEME_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9+-]*:")

# Adresy na GitHubu, které nejsou uživatelé ani organizace.
RESERVED_OWNERS = {
    "about",
    "collections",
    "enterprise",
    "explore",
    "features",
    "issues",
    "join",
    "login",
    "marketplace",
    "new",
    "notifications",
    "orgs",
    "organizations",
    "pricing",
    "pulls",
    "settings",
    "sponsors",
    "topics",
    "trending",
}


class InvalidRepoUrlError(ValueError):
    """Odkaz není platný odkaz na repozitář na GitHubu."""


@dataclass(frozen=True)
class RepoRef:
    """Repozitář na GitHubu určený vlastníkem a názvem."""

    owner: str
    name: str

    @property
    def url(self) -> str:
        """Kanonický odkaz na repozitář."""
        return f"https://github.com/{self.owner}/{self.name}"

    @property
    def full_name(self) -> str:
        return f"{self.owner}/{self.name}"

    @property
    def key(self) -> str:
        """Klíč pro porovnání – GitHub nerozlišuje velikost písmen ve jménech."""
        return self.full_name.lower()


def _path_from_url(raw: str) -> str:
    """Vrátí cestu (/vlastnik/repozitar/...) z webového nebo SSH odkazu."""
    ssh = SSH_PATTERN.match(raw)
    if ssh:
        return "/" + ssh.group("path")

    # Odkaz bez schématu (github.com/vlastnik/repo) doplníme o https://.
    if "://" not in raw:
        if BARE_SCHEME_PATTERN.match(raw):
            raise InvalidRepoUrlError("Odkaz musí začínat https://github.com/.")
        raw = "https://" + raw

    parts = urlsplit(raw)
    if parts.scheme.lower() not in {"http", "https"}:
        raise InvalidRepoUrlError("Odkaz musí začínat https://github.com/.")
    if parts.username or parts.password:
        raise InvalidRepoUrlError("Odkaz nesmí obsahovat přihlašovací údaje.")
    try:
        port = parts.port
    except ValueError as exc:
        raise InvalidRepoUrlError("Odkaz obsahuje neplatný port.") from exc
    if port is not None or (parts.hostname or "").lower() not in ALLOWED_HOSTS:
        raise InvalidRepoUrlError("Podporované jsou jen repozitáře na github.com.")
    return parts.path


def parse_repo_url(value: str) -> RepoRef:
    """Rozpozná odkaz na repozitář a vrátí vlastníka a název.

    Vyhodí InvalidRepoUrlError s českou zprávou, pokud odkaz není platný.
    """
    raw = value.strip()
    if not raw:
        raise InvalidRepoUrlError("Zadejte odkaz na repozitář.")
    if len(raw) > MAX_URL_LENGTH:
        raise InvalidRepoUrlError("Odkaz je příliš dlouhý.")
    if any(char.isspace() for char in raw):
        raise InvalidRepoUrlError("Odkaz nesmí obsahovat mezery.")

    segments = [segment for segment in _path_from_url(raw).split("/") if segment]
    if len(segments) < 2:
        raise InvalidRepoUrlError(
            "Odkaz musí vést na repozitář, např. https://github.com/vlastnik/repozitar."
        )

    owner, name = segments[0], segments[1]
    if name.lower().endswith(".git"):
        name = name[:-4]

    if not OWNER_PATTERN.match(owner) or "--" in owner or owner.lower() in RESERVED_OWNERS:
        raise InvalidRepoUrlError("Neplatný vlastník repozitáře.")
    if not REPO_PATTERN.match(name) or name in {".", ".."}:
        raise InvalidRepoUrlError("Neplatný název repozitáře.")

    return RepoRef(owner=owner, name=name)
