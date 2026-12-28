"""Skripty, které na počítači uživatele stáhnou projekt a spustí ho v Dockeru.

Text skriptů je ve složce templates. Doplňuje se do nich jen adresa repozitáře, commit,
složky pro sestavení, porty a názvy proměnných – vždy jako text v uvozovkách, který shell nevykoná.
Název větve ve skriptu není, stahuje se přesný commit.
"""

import re
import shlex
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from app.modules.ai.security import ConfigFile
from app.modules.projects.url_parser import RepoRef

TEMPLATES = Path(__file__).parent / "templates"
SHELL_SCRIPTS = ("start.sh", "stop.sh")
POWERSHELL_SCRIPTS = ("start.ps1", "stop.ps1")

_COMMIT = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
_PLACEHOLDER = re.compile(r"@@([A-Z]+)@@")


@dataclass(frozen=True)
class AppPort:
    """Port, na kterém je část projektu dostupná na počítači uživatele."""

    service: str
    port: int
    # Proměnná v .env, kterou jde port změnit.
    variable: str | None

    @property
    def url(self) -> str:
        return f"http://localhost:{self.port}"


def quote_powershell(value: str) -> str:
    """Text v jednoduchých uvozovkách. PowerShell za ně bere i typografické ‘ ’ ‚ ‛."""
    return "'" + re.sub("(['\u2018\u2019\u201a\u201b])", r"\1\1", value) + "'"


def _with_parents(folders: Iterable[str]) -> list[str]:
    """Složky i s nadřazenými: odkazem by mohla být kterákoli část cesty."""
    paths = {PurePosixPath(folder) for folder in folders}
    every = {str(part) for path in paths for part in (path, *path.parents)}
    return sorted(every - {"."})


def _render(
    template: str, quote: Callable[[str], str], separator: str, values: dict[str, list[str]]
) -> str:
    # Jeden průchod: značka uvnitř doplněné hodnoty zůstane obyčejným textem.
    return _PLACEHOLDER.sub(
        lambda match: separator.join(quote(value) for value in values[match.group(1)]), template
    )


def build_scripts(
    repo: RepoRef,
    commit_sha: str,
    folders: Iterable[str],
    ports: Iterable[AppPort] = (),
    required: Iterable[str] = (),
) -> list[ConfigFile]:
    """Složí start a stop pro macOS, Linux a Windows.

    `folders` jsou složky repozitáře, ze kterých se sestavuje (viz security.build_folders).
    `required` jsou proměnné prostředí, které musí doplnit uživatel.
    """
    if not _COMMIT.fullmatch(commit_sha):
        raise ValueError("Neplatný commit.")
    values = {"ADRESA": [repo.url], "COMMIT": [commit_sha], "SLOZKY": _with_parents(folders)}
    values["PORTY"] = [f"{item.port}:{item.variable or ''}:{item.service}" for item in ports]
    values["DOPLNIT"] = list(required)

    scripts: list[ConfigFile] = []
    for name in SHELL_SCRIPTS:
        template = (TEMPLATES / name).read_text(encoding="utf-8")
        scripts.append(ConfigFile(name, _render(template, shlex.quote, " ", values)))
    for name in POWERSHELL_SCRIPTS:
        # Konce řádků pro Windows jen v šabloně, doplněné hodnoty se měnit nesmí.
        template = (TEMPLATES / name).read_text(encoding="utf-8").replace("\n", "\r\n")
        # Bez značky BOM by Windows PowerShell 5.1 četl češtinu ve špatném kódování.
        scripts.append(
            ConfigFile(name, "\ufeff" + _render(template, quote_powershell, ", ", values))
        )
    return scripts
