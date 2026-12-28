"""Balíček ZIP pro spuštění projektu na počítači uživatele.

Obsahuje jen konfiguraci, skripty a návod. Soubory projektu stáhne až skript z GitHubu.
"""

import io
import re
import stat
import zipfile
from collections.abc import Sequence

import yaml

from app.core.errors import ConflictError
from app.modules.ai.security import COMPOSE_FILE, ENV_EXAMPLE_FILE, ConfigFile, build_folders
from app.modules.project_config.models import ProjectConfig
from app.modules.projects.models import Project
from app.modules.projects.url_parser import RepoRef
from app.modules.runner.scripts import AppPort, build_scripts

GUIDE_FILE = "NAVOD.txt"

_EMPTY_VARIABLE = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)=\s*(?:\"\"|'')?\s*")
_PORT = re.compile(r"127\.0\.0\.1:(?:\$\{([A-Z0-9_]+):-(\d+)\}|(\d+)):\d+(?:/tcp)?")


class RunNotAvailableError(ConflictError):
    code = "run_not_available"
    message = "Projekt ještě nemá konfiguraci ke spuštění. Nejdřív je potřeba AI analýza."


def can_run(files: Sequence[object], commit_sha: str | None) -> bool:
    """Bez souborů projekt spustit neumíme, bez commitu není co stáhnout."""
    return bool(files and commit_sha)


def app_ports(files: list[dict[str, str]]) -> list[AppPort]:
    """Porty sestavovaných částí projektu, ne databází a dalších hotových image."""
    compose = next((item["content"] for item in files if item["path"] == COMPOSE_FILE), None)
    if compose is None:
        return []
    return [
        AppPort(name, int(match.group(2) or match.group(3)), match.group(1))
        for name, service in yaml.safe_load(compose)["services"].items()
        if "build" in service
        for port in service.get("ports", [])
        if (match := _PORT.fullmatch(port))
    ]


def required_variables(files: list[dict[str, str]]) -> list[str]:
    """Prázdné proměnné s poznámkou DOPLŇTE (viz templates._env_example)."""
    names: list[str] = []
    note = ""
    content = next((item["content"] for item in files if item["path"] == ENV_EXAMPLE_FILE), "")
    for line in content.splitlines():
        if line.lstrip().startswith("#"):
            note += line
            continue
        match = _EMPTY_VARIABLE.fullmatch(line)
        if match and "DOPLŇTE" in note:
            names.append(match.group(1))
        note = ""
    return names


def _guide(repo: RepoRef, commit_sha: str, files: list[dict[str, str]]) -> str:
    ports = app_ports(files)
    lines = [
        f"SPUŠTĚNÍ PROJEKTU {repo.full_name}",
        "",
        f"Repozitář: {repo.url}",
        f"Commit:    {commit_sha}",
        "",
        "POZOR: Spouštíte cizí kód. Běží v Dockeru odděleně od vašich souborů, přesto spouštějte",
        "jen projekty, kterým věříte.",
        "",
        "1. Nainstalujte Docker (https://docs.docker.com/get-started/get-docker/) a Git",
        "   (https://git-scm.com/downloads). Docker spusťte.",
        "2. Otevřete terminál v této složce a spusťte:",
        "",
        "   macOS a Linux:  sh start.sh",
        "   Windows:        powershell -ExecutionPolicy Bypass -File start.ps1",
        "",
        "   Skript stáhne projekt do složky repo a spustí ho. Poprvé to může trvat několik minut.",
    ]
    if ports:
        lines += ["3. Otevřete v prohlížeči:", ""]
        lines += [f"   {item.service}: {item.url}" for item in ports]
    lines += [
        "",
        "NASTAVENÍ",
        "Při prvním spuštění vznikne ze souboru .env.example soubor .env. Hodnoty s poznámkou",
        "DOPLŇTE si musíte obstarat sami. Po každé změně souboru .env spusťte start znovu.",
    ]
    if variable := next((item.variable for item in ports if item.variable), None):
        lines.append(f"Když je port obsazený, přidejte do .env jiný, například {variable}=8123.")
    lines += [
        "",
        "UKONČENÍ",
        "   macOS a Linux:  sh stop.sh",
        "   Windows:        powershell -ExecutionPolicy Bypass -File stop.ps1",
        "",
        "Data databáze zůstanou. I s nimi projekt smažete příkazem: docker compose down --volumes",
        "",
    ]
    return "\n".join(lines)


def package_name(project: Project) -> str:
    # S vlastníkem: dva projekty stejného jména nesmí skončit ve stejné složce.
    return f"devshare-{project.repo_owner}-{project.repo_name}"


def build_package(project: Project, config: ProjectConfig | None) -> bytes:
    """Složí ZIP. Skript stáhne commit, pro který konfigurace vznikla, ne nejnovější.

    Chyba 409: projekt nemá konfiguraci, nebo ho spustit neumíme.
    """
    if config is None:
        raise RunNotAvailableError()
    if not can_run(config.files, config.commit_sha):
        raise RunNotAvailableError("Pro tento projekt nemáme konfiguraci ke spuštění.")

    repo = RepoRef(project.repo_owner, project.repo_name)
    guide = _guide(repo, config.commit_sha, config.files).replace("\n", "\r\n")
    files = [
        # Značka BOM a konce řádků: návod musí jít přečíst i v Poznámkovém bloku.
        ConfigFile(GUIDE_FILE, "\ufeff" + guide),
        *build_scripts(
            repo,
            config.commit_sha,
            build_folders(config.files),
            app_ports(config.files),
            required_variables(config.files),
        ),
        *(ConfigFile(item["path"], item["content"]) for item in config.files),
    ]
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for item in files:
            info = zipfile.ZipInfo(
                f"{package_name(project)}/{item.path}", config.updated_at.timetuple()[:6]
            )
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3  # Unix, jinak by se práva souborů ignorovala
            mode = 0o755 if item.path.endswith(".sh") else 0o644
            info.external_attr = (stat.S_IFREG | mode) << 16
            archive.writestr(info, item.content.encode("utf-8"))
    return buffer.getvalue()
