"""Bezpečnostní kontrola souborů ke spuštění.

Stejná kontrola platí pro soubory ze šablon, Dockerfile z cizího repozitáře i ruční úpravy
autora. Povolené je jen to, co je tu vyjmenované – neznámý klíč, instrukce nebo tvar hodnoty
se odmítne, i když by nevadil. Cílem je, aby se kontejner nedostal k souborům, síti
a proměnným počítače, na kterém poběží. Co dělá samotný program v kontejneru, kontrola neřeší.
"""

import json
import posixpath
import re
from collections.abc import Collection, Iterable, Iterator, Sequence
from dataclasses import dataclass
from typing import Any

import yaml

from app.core.errors import AppError
from app.modules.ai.secrets import contains_known_secret, is_real_secret

REPO_DIR = "repo"
COMPOSE_FILE = "docker-compose.yml"
ENV_FILE = ".env"
ENV_EXAMPLE_FILE = ".env.example"

MAX_FILES = 12
MAX_FILE_LENGTH = 50_000
MAX_YAML_DEPTH = 20
MAX_ARG_LENGTH = 300

ALLOWED_IMAGES = frozenset(
    {
        # běhová prostředí
        "node",
        "python",
        "oven/bun",
        "denoland/deno",
        "ghcr.io/astral-sh/uv",
        # základní systémy
        "alpine",
        "debian",
        "ubuntu",
        # webové servery
        "nginx",
        "nginxinc/nginx-unprivileged",
        "httpd",
        "caddy",
        # databáze
        "postgres",
        "pgvector/pgvector",
        "postgis/postgis",
        "mysql",
        "mariadb",
        "mongo",
        "redis",
        "valkey/valkey",
        "memcached",
    }
)

# Tyto proměnné v souboru .env neplatí pro projekt, ale mění chování samotného Dockeru.
# COMPOSE_FILE by třeba nahradil zkontrolovaný docker-compose.yml jiným souborem.
_DOCKER_VARIABLE = re.compile(r"(?:COMPOSE|DOCKER|BUILDKIT|BUILDX)_", re.IGNORECASE)

# I samostatné poloviny znaků mimo základní Unicode, které databáze neumí uložit.
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f\ud800-\udfff]")


@dataclass(frozen=True)
class ConfigFile:
    path: str
    content: str


@dataclass(frozen=True)
class ConfigProblem:
    """Proč soubor neprošel. Zpráva je pro uživatele."""

    path: str
    message: str


class UnsafeConfigError(AppError):
    status_code = 422
    code = "unsafe_config"
    message = "Konfigurace neprošla bezpečnostní kontrolou."


def docker_project_name(owner: str, repo: str) -> str:
    """Jméno, pod kterým Docker drží kontejnery a svazky projektu.

    Vlastník na GitHubu nemá v názvu podtržítko, takže se „a-b/c“ a „a/b-c“ nepomíchají.
    """
    owner, repo = (re.sub(r"[^a-z0-9]+", "-", part.lower()).strip("-") for part in (owner, repo))
    return f"devshare-{owner}_{repo or 'projekt'}"


def is_docker_variable(name: str) -> bool:
    return _DOCKER_VARIABLE.match(name) is not None


def is_allowed_image(image: str) -> bool:
    """Image ze seznamu, s verzí i bez ní. Neplatí pro názvy s proměnnou."""
    match = re.fullmatch(
        r"(?:docker\.io/)?(?:library/(?=[^/]+$))?([a-z0-9][a-z0-9._/-]*)"
        r"(?::[A-Za-z0-9_][A-Za-z0-9_.-]*)?(?:@sha256:[0-9a-f]{64})?",
        image,
    )
    return match is not None and match.group(1) in ALLOWED_IMAGES


def _quote(value: object) -> str:
    text = str(value)
    return f"„{text if len(text) <= 80 else text[:79] + '…'}“"


# --- Dockerfile ---------------------------------------------------------------------------

_INSTRUCTIONS = frozenset(
    ("ADD", "ARG", "CMD", "COPY", "ENTRYPOINT", "ENV", "EXPOSE", "FROM", "HEALTHCHECK", "LABEL")
    + ("MAINTAINER", "RUN", "SHELL", "STOPSIGNAL", "USER", "VOLUME", "WORKDIR")
)
_DIRECTIVE = re.compile(r"[ \t]*(?:#|//)[ \t]*(syntax|escape)[ \t]*=(.*)", re.I)
_RUN_FLAG = re.compile(
    r"--mount=type=(?:cache|bind|tmpfs)(?:,[\w.:/=-]+)*|--network=(?:default|none)"
)
_COPY_FLAG = re.compile(
    r"--(?:(?:from|chown|chmod|exclude|checksum)=[\w.,:@/*+-]+"
    r"|(?:link|parents|keep-git-dir)(?:=(?:true|false))?)"
)
# Názvy voleb uvnitř --mount bere Docker bez ohledu na velikost písmen.
_FROM_IMAGE = re.compile(r"[,-]from=([^,]+)", re.IGNORECASE)
_STAGE_NAME = re.compile(r"[a-z][a-z0-9_.-]*")
_GLOBAL_ARG = re.compile(r"\w+(?:=([\"']?)[\w./:@${}+-]*\1)?")


def parse_dockerfile(content: str) -> list[tuple[str, str]]:
    """Instrukce a jejich argumenty, bez komentářů a s připojenými pokračovacími řádky.

    Dělí řádky stejně jako Docker, jinak by kontrola četla jiný soubor než on: dvě zpětná
    lomítka na konci řádku nepokračují, prázdný řádek pokračování neukončí a řádky se
    spojují bez mezery.
    """
    joined: list[str] = []
    continues = False
    for line in content.removeprefix("\ufeff").replace("\r\n", "\n").split("\n"):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        text = re.sub(r"(?<!\\)\\[ \t]*\Z", "", line)
        if continues:
            joined[-1] += text
        else:
            joined.append(text)
        continues = text != line
    instructions = [line.split(maxsplit=1) for line in joined if line.strip()]
    return [
        (parts[0].upper(), parts[1].strip() if len(parts) > 1 else "") for parts in instructions
    ]


def _flags(argument: str) -> tuple[list[str], list[str]]:
    """Volby na začátku argumentu a zbylá slova."""
    words = argument.split()
    count = next((i for i, word in enumerate(words) if not word.startswith("--")), len(words))
    return words[:count], words[count:]


def _is_json_list(argument: str, flags: list[str]) -> bool:
    """Zápis ["program", "argument"]. Co není platný JSON, bere Docker jako obyčejný příkaz."""
    for flag in flags:
        argument = argument.removeprefix(flag).lstrip()
    try:
        value = json.loads(argument)
    except (ValueError, RecursionError):
        return False
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def _resolve(text: str, arguments: dict[str, str]) -> str:
    """Dosadí hodnoty ARG do názvu image. Neznámá proměnná zůstane a kontrolou neprojde."""

    def value(match: re.Match[str]) -> str:
        name, default = match.group(1) or match.group(3), match.group(2)
        return arguments.get(name) or default or match.group(0)

    return re.sub(r"\$\{(\w+)(?::-([\w.-]*))?\}|\$(\w+)", value, text)


def dockerfile_problems(content: str) -> list[str]:
    problems: list[str] = []
    if content.lstrip("\ufeff \t\r\n").startswith("{"):
        return ["Soubor nemá tvar Dockerfile."]
    for line in content.lstrip("\ufeff").replace("\r\n", "\n").split("\n"):
        if match := _DIRECTIVE.fullmatch(line):
            name, value = match.group(1).lower(), match.group(2).strip()
            if name == "escape" and value != "\\":
                problems.append("Změna znaku pro pokračování řádku (escape) není povolená.")
            if name == "syntax" and not re.fullmatch(r"docker/dockerfile:[\w.-]+", value):
                problems.append(f"Nepovolená syntaxe Dockerfile {_quote(value)}.")

    arguments: dict[str, str] = {}
    stages: set[str] = set()
    has_stage = False

    def check_image(image: str) -> None:
        if image.lower() not in stages and not is_allowed_image(image):
            problems.append(f"Image {_quote(image)} není na seznamu povolených.")

    for name, argument in parse_dockerfile(content):
        flags, words = _flags(argument)
        if name not in _INSTRUCTIONS:
            problems.append(f"Neznámá nebo nepovolená instrukce {_quote(name)}.")
        elif name == "ARG" and not has_stage:
            for word in words:
                if not _GLOBAL_ARG.fullmatch(word):
                    problems.append(f"Nepovolená hodnota ARG před FROM {_quote(word)}.")
                key, has_value, value = word.partition("=")
                if not has_value:
                    # ARG bez hodnoty tu dřívější nezruší.
                    continue
                value = _resolve(value.strip("\"'"), arguments)
                if len(value) > MAX_ARG_LENGTH:
                    # Hodnoty složené ze sebe navzájem by rostly, dokud nedojde paměť.
                    problems.append(f"Hodnota ARG {_quote(key)} je moc dlouhá.")
                    value = ""
                arguments[key] = value
        elif name == "FROM":
            has_stage = True
            check_image(_resolve(words[0], arguments) if words else "")
            if len(words) == 3 and words[1].upper() == "AS":
                stage = words[2].lower()
                if _STAGE_NAME.fullmatch(stage):
                    stages.add(stage)
                else:
                    problems.append(f"Neplatný název části {_quote(words[2])} u instrukce FROM.")
        elif name in ("RUN", "COPY", "ADD"):
            allowed = _RUN_FLAG if name == "RUN" else _COPY_FLAG
            for flag in flags:
                if not allowed.fullmatch(flag):
                    problems.append(f"Nepovolená volba {_quote(flag)} u instrukce {name}.")
                elif (source := _FROM_IMAGE.search(flag)) and not source.group(1).isdecimal():
                    check_image(source.group(1))
            # Text za << může obsahovat cokoli, řádky by se pak nedaly spolehlivě rozlišit.
            has_heredoc = any(re.fullmatch(r"\d*<<-?[^<]+", word) for word in words)
            if has_heredoc and not _is_json_list(argument, flags):
                problems.append("Víceřádkový vstup (<<EOF) není v Dockerfile povolený.")
                break
    if not has_stage:
        problems.append("Chybí instrukce FROM.")
    return problems


# --- docker-compose.yml -------------------------------------------------------------------

_FREE_SERVICE_KEYS = frozenset(
    ("command", "depends_on", "entrypoint", "expose", "healthcheck", "init", "platform")
    + ("restart", "user", "working_dir")
)
_PORT = re.compile(
    r"127\.0\.0\.1:(?:[0-9]{1,5}|\$\{HOST_PORT_[A-Z0-9_]+:-[0-9]{1,5}\}):[0-9]{1,5}(?:/tcp|/udp)?"
)
_SERVICE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,62}")
_VOLUME = re.compile(r"([A-Za-z0-9][A-Za-z0-9_.-]*):(/[^:$]*)(?::(?:ro|rw))?")


def _load_yaml(content: str) -> Any:
    """Načte YAML bez odkazů a značek, které Docker může vyložit jinak než tato kontrola."""
    depth = 0
    for event in yaml.parse(content, Loader=yaml.SafeLoader):
        if isinstance(event, yaml.CollectionStartEvent):
            depth += 1
        elif isinstance(event, yaml.CollectionEndEvent):
            depth -= 1
        if depth > MAX_YAML_DEPTH:
            # Tisíce otevřených závorek by se zpracovávaly desítky sekund.
            raise ValueError("Tolik vnořených úrovní není v docker-compose.yml povolené.")
        if isinstance(event, yaml.AliasEvent) or getattr(event, "anchor", None):
            raise ValueError("Odkazy (& a *) nejsou v docker-compose.yml povolené.")
        if getattr(event, "tag", None):
            raise ValueError("Značky (!) nejsou v docker-compose.yml povolené.")
        if isinstance(event, yaml.ScalarEvent) and event.style is None and len(event.value) > 1000:
            # Python by z tisíců číslic skládal obří číslo.
            raise ValueError("Tak dlouhé hodnoty bez uvozovek nejsou povolené.")
    return yaml.safe_load(content)


def _strings(value: Any) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from _strings(key)
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def _build_problems(build: Any, dockerfiles: set[str], folders: Collection[str]) -> Iterator[str]:
    if isinstance(build, str):
        build = {"context": build}
    if not isinstance(build, dict) or not build.keys() <= {"context", "dockerfile", "target"}:
        yield "build smí obsahovat jen context, dockerfile a target."
        return
    context, dockerfile = build.get("context"), build.get("dockerfile", "Dockerfile")
    if not isinstance(context, str) or not isinstance(dockerfile, str):
        yield "context a dockerfile musí být text."
        return
    folder = posixpath.normpath(context)
    # Složka musí v repozitáři opravdu být. Na jejím místě by mohl být odkaz jinam do počítače.
    is_real = folder == REPO_DIR or (
        folder.startswith(f"{REPO_DIR}/") and folder.removeprefix(f"{REPO_DIR}/") in folders
    )
    if ".." in context.split("/") or not is_real:
        yield f"Složka {_quote(context)} v repozitáři (./{REPO_DIR}) není."
    elif dockerfile not in {"../" * (folder.count("/") + 1) + name for name in dockerfiles}:
        yield f"Dockerfile {_quote(dockerfile)} není mezi soubory konfigurace."


def build_folders(files: Iterable[dict[str, str]]) -> frozenset[str]:
    """Složky repozitáře, ze kterých se podle uložených (už zkontrolovaných) souborů sestavuje."""
    folders = {"."}
    for item in files:
        if item["path"] == COMPOSE_FILE:
            for service in _load_yaml(item["content"])["services"].values():
                build = service.get("build")
                if build:
                    folders.add(posixpath.relpath(build["context"], REPO_DIR))
    return frozenset(folders)


def _environment_problems(environment: Any) -> Iterator[str]:
    if isinstance(environment, list):
        pairs = [str(item).partition("=") for item in environment]
        environment = {name: value if equals else None for name, equals, value in pairs}
    if not isinstance(environment, dict):
        yield "environment musí být seznam proměnných."
        return
    for name, value in environment.items():
        if value is None:
            yield f"Proměnná {_quote(name)} nemá hodnotu, převzala by se z vašeho počítače."
        elif is_real_secret(str(name), str(value)):
            yield f"Proměnná {_quote(name)} vypadá jako skutečná tajná hodnota."


def _env_file_problems(env_file: Any) -> Iterator[str]:
    for item in env_file if isinstance(env_file, list) else [env_file]:
        if isinstance(item, dict) and item.keys() <= {"path", "required"}:
            item = item.get("path")
        if item not in (ENV_FILE, f"./{ENV_FILE}"):
            yield f"env_file smí být jen {ENV_FILE}."


def _list_problems(key: str, items: Any, volumes: set[str]) -> Iterator[str]:
    """Seznamy, u kterých se hlídá tvar každé položky: porty, svazky a security_opt."""
    if not isinstance(items, list):
        yield f"{key} musí být seznam."
        return
    for item in items:
        text = item if isinstance(item, str) else ""
        if key == "ports" and not _PORT.fullmatch(text):
            yield (
                f"Port {_quote(item)} musí být dostupný jen z tohoto počítače, "
                've tvaru "127.0.0.1:3000:3000".'
            )
        if key == "volumes":
            match = _VOLUME.fullmatch(text)
            if match is None or match.group(1) not in volumes:
                yield (
                    f"Svazek {_quote(item)} není povolený. Složky počítače připojit nejde, "
                    "jen pojmenované svazky ze sekce volumes."
                )
        if key == "security_opt" and text != "no-new-privileges:true":
            yield f"Nastavení security_opt {_quote(item)} není povolené."


def _service_problems(
    service: Any, dockerfiles: set[str], volumes: set[str], folders: Collection[str]
) -> Iterator[str]:
    if not isinstance(service, dict):
        yield "Služba musí mít nastavení."
        return
    if ("image" in service) == ("build" in service):
        yield "Služba musí mít buď image, nebo build."
    for key, value in service.items():
        if key == "image":
            if not isinstance(value, str) or not is_allowed_image(value):
                yield f"Image {_quote(value)} není na seznamu povolených."
        elif key == "build":
            yield from _build_problems(value, dockerfiles, folders)
        elif key == "environment":
            yield from _environment_problems(value)
        elif key == "env_file":
            yield from _env_file_problems(value)
        elif key in ("ports", "volumes", "security_opt"):
            yield from _list_problems(key, value, volumes)
        elif key not in _FREE_SERVICE_KEYS:
            yield f"Nastavení {_quote(key)} není povolené."
        # Docker by místo $PROMĚNNÁ dosadil hodnotu z počítače. Tvar portů je hlídaný výš.
        if key != "ports" and any("$" in text.replace("$$", "") for text in _strings(value)):
            yield f"Nastavení {_quote(key)} nesmí obsahovat proměnné ($). Znak $ se píše $$."


def _compose_problems(
    content: str, dockerfiles: set[str], folders: Collection[str], project_name: str
) -> Iterator[str]:
    try:
        data = _load_yaml(content)
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        yield "Soubor není platný YAML" + (f" (řádek {mark.line + 1})." if mark else ".")
        return
    except ValueError as exc:
        # Vlastní zprávy z _load_yaml, jinak nesmyslná hodnota (třeba datum 2026-99-99).
        is_own = "povolené" in str(exc)
        yield str(exc) if is_own else "Soubor obsahuje neplatnou hodnotu."
        return
    if not isinstance(data, dict) or not isinstance(data.get("services"), dict):
        yield "Chybí seznam služeb (services)."
        return
    for key in data.keys() - {"name", "services", "volumes"}:
        yield f"Sekce {_quote(key)} není povolená."
    if data.get("name") != project_name:
        # Pod cizím jménem by se projekt dostal ke svazkům jiného projektu v tomto počítači
        # a ukončení by smazalo jeho kontejnery.
        yield f"Název projektu (name) musí být {_quote(project_name)}."
    volumes = data.get("volumes") or {}
    if not isinstance(volumes, dict) or any(volumes.values()):
        # Nastavením svazku jde připojit libovolná složka počítače.
        yield "Svazky v sekci volumes nesmí mít žádné nastavení."
        volumes = {}
    if not data["services"]:
        yield "Chybí seznam služeb (services)."
    for service_name, service in data["services"].items():
        # Jméno se píše i do návodu. YAML navíc čte „on“ nebo „1“ jako jiný typ než text.
        if not isinstance(service_name, str) or not _SERVICE_NAME.fullmatch(service_name):
            yield (
                f"Název služby {_quote(service_name)} smí obsahovat jen písmena bez diakritiky, "
                "číslice, tečku, - a _. Číslo nebo slovo jako on napište do uvozovek."
            )
            continue
        for message in _service_problems(service, dockerfiles, set(map(str, volumes)), folders):
            yield f"Služba {_quote(service_name)}: {message}"


# --- .env.example -------------------------------------------------------------------------

# Jen jednoznačný tvar. Řádek bez = nebo hodnota s $ by se doplnily z počítače uživatele.
_ENV_LINE = re.compile(
    r"([A-Za-z_][A-Za-z0-9_]*)="
    r"(?:'([^'\\]*)'[ \t]*|\"((?:[^\"\\$]|\\.)*)\"[ \t]*|((?!\s*[\"'])[^$]*))"
)


def _env_problems(content: str) -> Iterator[str]:
    for number, line in enumerate(content.replace("\r\n", "\n").split("\n"), start=1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = _ENV_LINE.fullmatch(line)
        if match is None:
            yield (
                f"Řádek {number} musí mít tvar NAZEV=hodnota na jednom řádku. "
                "Hodnota se znakem $ patří do jednoduchých uvozovek, bez zpětných lomítek."
            )
            continue
        name = match.group(1)
        value = next((group.strip() for group in match.groups()[1:] if group), "")
        if is_docker_variable(name):
            yield f"Proměnná {_quote(name)} mění nastavení Dockeru, a proto není povolená."
        elif name.upper().startswith("HOST_PORT_") and not re.fullmatch(r"[0-9]{1,5}", value):
            yield f"Proměnná {_quote(name)} musí být číslo portu."
        elif is_real_secret(name, value):
            yield (
                f"Proměnná {_quote(name)} vypadá jako skutečná tajná hodnota. "
                "Nechte ji prázdnou nebo použijte zástupný text."
            )


# --- Celá konfigurace ---------------------------------------------------------------------


def config_problems(
    files: Sequence[ConfigFile], folders: Collection[str], project_name: str
) -> list[ConfigProblem]:
    """Všechny důvody, proč konfiguraci nejde použít. Prázdný seznam = je v pořádku.

    `folders` jsou skutečné složky repozitáře (viz checks.repo_folders), `project_name`
    jméno projektu v Dockeru (viz docker_project_name).
    """
    paths = [item.path for item in files]
    dockerfiles = {
        path for path in paths if re.fullmatch(r"Dockerfile(?:\.[a-z0-9][a-z0-9-]*)?", path)
    }
    problems: list[ConfigProblem] = []
    if COMPOSE_FILE not in paths:
        problems.append(ConfigProblem(COMPOSE_FILE, f"Chybí soubor {COMPOSE_FILE}."))
    if len(files) > MAX_FILES:
        problems.append(ConfigProblem("", f"Konfigurace smí mít nejvýše {MAX_FILES} souborů."))
        return problems

    for index, item in enumerate(files):
        messages: list[str] = []
        if item.path in paths[:index]:
            messages.append("Soubor je v konfiguraci dvakrát.")
        elif item.path not in dockerfiles | {COMPOSE_FILE, ENV_EXAMPLE_FILE}:
            messages.append("Tento soubor do konfigurace nepatří.")
        elif len(item.content) > MAX_FILE_LENGTH:
            messages.append(f"Soubor smí mít nejvýše {MAX_FILE_LENGTH} znaků.")
        elif _CONTROL.search(item.content.replace("\r\n", "\n")):
            messages.append("Soubor obsahuje nepovolené řídicí znaky.")
        else:
            if contains_known_secret(item.content):
                messages.append("Soubor obsahuje skutečný klíč nebo token.")
            if item.path == COMPOSE_FILE:
                messages += _compose_problems(item.content, dockerfiles, folders, project_name)
            elif item.path == ENV_EXAMPLE_FILE:
                messages += _env_problems(item.content)
            else:
                messages += dockerfile_problems(item.content)
        problems += [ConfigProblem(item.path, text) for text in dict.fromkeys(messages)]
    return problems


def require_safe_config(
    files: Sequence[ConfigFile], folders: Collection[str], project_name: str
) -> None:
    """Pro ruční úpravy: vyhodí chybu se seznamem všech problémů."""
    if problems := config_problems(files, folders, project_name):
        raise UnsafeConfigError(
            details=[{"path": item.path, "message": item.message} for item in problems]
        )
