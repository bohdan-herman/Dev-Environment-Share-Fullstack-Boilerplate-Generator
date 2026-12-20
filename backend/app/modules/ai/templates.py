"""Soubory ke spuštění projektu: Dockerfile, docker-compose.yml a .env.example.

AI vrací jen údaje, text souborů skládá server. Rozložení na počítači uživatele:

    docker-compose.yml, Dockerfile, .env    ← konfigurace odsud
    repo/                                   ← stažený repozitář, nic se v něm nemění

Když má služba v repozitáři vlastní použitelný Dockerfile, převezme se jeho obsah.
"""

import json
import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any

import yaml

from app.modules.ai.detection import COMPOSE_FILES
from app.modules.ai.result import AnalysisResult, Database, EnvironmentVariable, Service
from app.modules.ai.secrets import mask_secrets
from app.modules.projects.models import Project

REPO_DIR = "repo"
COMPOSE_FILE = "docker-compose.yml"
ENV_FILE = ".env"
ENV_EXAMPLE_FILE = ".env.example"

# Přihlašovací údaje místní databáze. Stejné uvádí i zadání pro Claude (prompts.py).
DB_USER = "app"
# Zástupná hodnota pro tajné proměnné, u kterých stačí libovolný dlouhý text.
LOCAL_SECRET = "jen-pro-mistni-spusteni-zmente-me"

_DB_HEALTH = {"interval": "5s", "timeout": "5s", "retries": 20, "start_period": "10s"}

DATABASE_SERVICES: dict[Database, dict[str, Any]] = {
    "postgresql": {
        "image": "postgres:17-alpine",
        "environment": {
            "POSTGRES_USER": DB_USER,
            "POSTGRES_PASSWORD": DB_USER,
            "POSTGRES_DB": DB_USER,
        },
        "volumes": ["postgresql-data:/var/lib/postgresql/data"],
        "healthcheck": {"test": ["CMD-SHELL", f"pg_isready -h 127.0.0.1 -U {DB_USER}"]},
    },
    "mysql": {
        "image": "mysql:8.4",
        "environment": {
            "MYSQL_USER": DB_USER,
            "MYSQL_PASSWORD": DB_USER,
            "MYSQL_DATABASE": DB_USER,
            "MYSQL_ROOT_PASSWORD": DB_USER,
        },
        "volumes": ["mysql-data:/var/lib/mysql"],
        # Přes TCP, protože při první inicializaci běží dočasný server jen na socketu.
        "healthcheck": {
            "test": ["CMD-SHELL", f"mysqladmin ping -h 127.0.0.1 -u{DB_USER} -p{DB_USER}"]
        },
    },
    "mongodb": {
        "image": "mongo:8",
        "volumes": ["mongodb-data:/data/db"],
        "healthcheck": {"test": ["CMD-SHELL", "mongosh --quiet --eval 'db.runCommand(\"ping\")'"]},
    },
    "redis": {
        "image": "redis:8-alpine",
        "volumes": ["redis-data:/data"],
        "healthcheck": {"test": ["CMD", "redis-cli", "ping"]},
    },
}


@dataclass(frozen=True)
class ConfigFile:
    path: str
    content: str


@dataclass(frozen=True)
class OwnDockerfile:
    """Dockerfile z repozitáře, který jde použít beze změny."""

    path: str
    content: str
    # Složka, ze které se sestavuje ("" = kořen repozitáře).
    context: str
    port: int | None
    # Výsledkem je jen webový server se sestaveným frontendem.
    is_static_server: bool


@dataclass(frozen=True)
class ConfigSource:
    """Co je z projektu potřeba pro sestavení souborů."""

    project_name: str
    dockerfiles: dict[str, OwnDockerfile] = field(default_factory=dict)

    @classmethod
    def from_project(cls, project: Project) -> "ConfigSource":
        name = re.sub(r"[^a-z0-9]+", "-", f"{project.repo_owner}-{project.repo_name}".lower())
        return cls(f"devshare-{name.strip('-')}", _own_dockerfiles(project))


# --- Vlastní Dockerfile z repozitáře ------------------------------------------------------


def _folder(path: str) -> str:
    folder = str(PurePosixPath(path).parent)
    return "" if folder == "." else folder


def _compose_builds(project: Project) -> dict[str, str | None]:
    """Dockerfile → složka, ze které ho sestavuje compose soubor v kořeni repozitáře.

    None = sestavení potřebuje další nastavení (argumenty, cíl), které neumíme převzít.
    """
    content = next(
        (
            item.get("content")
            for name in COMPOSE_FILES
            for item in project.key_files
            if item["path"].lower() == name
        ),
        None,
    )
    try:
        data = yaml.safe_load(content or "")
    except (yaml.YAMLError, ValueError, RecursionError):
        return {}
    services = data.get("services") if isinstance(data, dict) else None
    builds: dict[str, str | None] = {}
    for service in services.values() if isinstance(services, dict) else []:
        build = service.get("build") if isinstance(service, dict) else None
        if isinstance(build, str):
            build = {"context": build}
        if not isinstance(build, dict):
            continue
        context, dockerfile = build.get("context", "."), build.get("dockerfile", "Dockerfile")
        if not isinstance(context, str) or not isinstance(dockerfile, str):
            continue
        folder = str(PurePosixPath(context))
        folder = "" if folder == "." else folder
        path = str(PurePosixPath(folder, dockerfile))
        # Cizí cesta (../, /etc, $X) tu nevadí: neodpovídá žádnému souboru v repozitáři.
        builds[path] = folder if build.keys() <= {"context", "dockerfile"} else None
    return builds


def _parse_dockerfile(content: str) -> list[tuple[str, str]]:
    """Instrukce a jejich argumenty, bez komentářů a s připojenými pokračovacími řádky."""
    lines = [line for line in content.splitlines() if not line.lstrip().startswith("#")]
    joined = re.sub(r"\\[ \t]*\n", " ", "\n".join(lines))
    instructions = [line.strip().split(maxsplit=1) for line in joined.splitlines() if line.strip()]
    return [(parts[0].upper(), parts[1] if len(parts) > 1 else "") for parts in instructions]


def _usable_dockerfile(item: dict[str, Any], context: str) -> OwnDockerfile | None:
    """Použije se jen celý soubor, u kterého je jasné, co spouští a že nic dalšího nechce."""
    content = item.get("content")
    if not content or item.get("truncated") or mask_secrets(content)[1]:
        return None
    instructions = _parse_dockerfile(content)
    stages = [index for index, (name, _) in enumerate(instructions) if name == "FROM"]
    if not stages or any(name == "RUN" and "--mount=type=s" in arg for name, arg in instructions):
        return None
    last_stage = instructions[stages[-1] :]
    images = [word for word in last_stage[0][1].split() if not word.startswith("--")]
    if not images:
        return None
    is_static = PurePosixPath(images[0]).name.startswith(("nginx", "httpd"))
    if not is_static and not {"CMD", "ENTRYPOINT"} & {name for name, _ in last_stage}:
        return None
    ports = [
        int(match.group(1))
        for name, arg in last_stage
        if name == "EXPOSE" and (match := re.match(r"(\d{1,5})(?:/tcp)?(?:\s|$)", arg))
    ]
    port = next((port for port in ports if 1 <= port <= 65535), 80 if is_static else None)
    return OwnDockerfile(item["path"], content, context, port, is_static)


def _own_dockerfiles(project: Project) -> dict[str, OwnDockerfile]:
    """Použitelné soubory Dockerfile podle složky, ve které leží."""
    builds = _compose_builds(project)
    found: dict[str, OwnDockerfile] = {}
    for item in project.key_files:
        path = item["path"]
        if PurePosixPath(path).name != "Dockerfile":
            continue
        context = builds.get(path, _folder(path))
        if context is not None and (dockerfile := _usable_dockerfile(item, context)):
            found[_folder(path)] = dockerfile
    return found


# --- Dockerfile ---------------------------------------------------------------------------


def _shell(instruction: str, command: str) -> str:
    """Příkaz pro RUN nebo CMD.

    Běžný příkaz zůstane čitelný. Co by si Dockerfile mohl vyložit po svém (volby, zpětné
    lomítko na konci řádku, heredoc), se zapíše jako JSON, kde platí doslova.
    """
    if re.match(r"[A-Za-z0-9_./]", command) and "\\" not in command and "<<" not in command:
        return f"{instruction} {command}"
    return f"{instruction} {json.dumps(['sh', '-c', command], ensure_ascii=False)}"


def _dockerfile(service: Service) -> str:
    lines = [f"FROM {service.image}", "WORKDIR /app", "COPY . ."]
    if service.path:
        lines.append(f"WORKDIR /app/{service.path}")
    if service.install_command:
        lines.append(_shell("RUN", service.install_command))
    if service.build_command:
        lines.append(_shell("RUN", service.build_command))
    if service.port:
        lines.append(f"EXPOSE {service.port}")
    lines.append(_shell("CMD", service.start_command))
    return "\n".join(lines) + "\n"


# --- docker-compose.yml -------------------------------------------------------------------


def _host_port(port: int, used: set[int]) -> int:
    """Port na počítači uživatele: pokud možno stejný, bez kolizí a mimo vyhrazené do 1023."""
    candidate = port if port >= 1024 else 8000 + port
    while candidate in used:
        candidate = candidate + 1 if candidate < 65535 else 1024
    used.add(candidate)
    return candidate


def _app_service(
    name: str, dockerfile: str, context: str, port: int | None, host_port: int | None
) -> dict[str, Any]:
    folder = PurePosixPath(REPO_DIR, context)
    service: dict[str, Any] = {
        "build": {
            "context": f"./{folder}",
            # Dockerfile leží vedle složky repo, cesta je relativní ke kontextu.
            "dockerfile": "../" * len(folder.parts) + dockerfile,
        },
        "env_file": [{"path": ENV_FILE, "required": False}],
        "init": True,
        "restart": "no",
        "security_opt": ["no-new-privileges:true"],
    }
    if port:
        service["environment"] = {"PORT": str(port)}
        variable = "HOST_PORT_" + name.upper().replace("-", "_")
        service["ports"] = [f"127.0.0.1:${{{variable}:-{host_port}}}:{port}"]
    return service


def _yaml(data: dict[str, Any]) -> str:
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=1000)


# --- .env.example -------------------------------------------------------------------------


def _env_value(value: str) -> str:
    """Hodnota, kterou docker compose přečte doslova (bez dosazování $PROMĚNNÝCH)."""
    if re.fullmatch(r"[\w./:@%+,?&=-]*", value):
        return value
    escaped = value.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$")
    return f'"{escaped}"'


def _secret_placeholder(name: str, has_database: bool) -> str:
    """Zástupná hodnota pro tajnou proměnnou. Prázdná = hodnotu musí doplnit uživatel."""
    words = set(re.split(r"_+", name.upper()))
    is_password = words & {"PASSWORD", "PASS", "PWD", "PGPASSWORD"}
    is_for_database = words & {"DB", "DATABASE", "POSTGRES", "PG", "PGPASSWORD", "MYSQL", "SQL"}
    if has_database and is_password and is_for_database:
        return DB_USER
    # Klíče k cizím službám si uživatel musí obstarat, zástupná hodnota by jen mátla.
    if words & {"API", "CLIENT", "STRIPE", "AWS", "WEBHOOK", "GITHUB", "GOOGLE", "ACCESS"}:
        return ""
    is_local = words & {"SECRET", "JWT", "SESSION", "SALT", "PEPPER", "COOKIE", "SIGNING"}
    return LOCAL_SECRET if is_local else ""


def _env_example(variables: list[EnvironmentVariable], has_database: bool) -> str:
    lines = ["# Nastavení projektu pro místní spuštění."]
    for item in variables:
        value = item.example
        note = item.description
        if item.is_secret:
            value = _secret_placeholder(item.name, has_database)
            if not value:
                note = f"DOPLŇTE: {note}"
        lines += ["", *([f"# {note}"] if note else []), f"{item.name}={_env_value(value)}"]
    return "\n".join(lines) + "\n"


# --- Celá konfigurace ---------------------------------------------------------------------


def build_config(result: AnalysisResult, source: ConfigSource) -> list[ConfigFile]:
    """Složí soubory ke spuštění. Projekt bez služeb žádné nemá."""
    if not result.services:
        return []

    databases = [name for name in result.databases if name in DATABASE_SERVICES]
    files: list[ConfigFile] = []
    services: dict[str, Any] = {}
    notes: list[str] = []
    used_ports: set[int] = set()
    is_single = len(result.services) == 1
    for service in result.services:
        name = service.name
        while name in databases or name in services:
            name += "-app"
        file_name = "Dockerfile" if is_single else f"Dockerfile.{name}"

        own = source.dockerfiles.get(service.path)
        if own is None and is_single:
            # Jediná služba v podsložce, ale Dockerfile pro ni leží v kořeni.
            own = source.dockerfiles.get("")
        # Webový server frontendu bývá nastavený na jména služeb z původního compose souboru.
        if own and own.is_static_server and not is_single:
            own = None
        # Dvě služby ve stejné složce jeden Dockerfile nerozliší.
        if own and [item.path for item in result.services].count(service.path) > 1:
            own = None

        port = own.port or service.port if own else service.port
        files.append(ConfigFile(file_name, own.content if own else _dockerfile(service)))
        services[name] = _app_service(
            name,
            file_name,
            own.context if own else "",
            port,
            _host_port(port, used_ports) if port else None,
        )
        if databases:
            services[name]["depends_on"] = {
                database: {"condition": "service_healthy"} for database in databases
            }
        if own:
            notes.append(f"# {file_name} je převzatý z repozitáře ({own.path}).\n")

    for database in databases:
        template = DATABASE_SERVICES[database]
        services[database] = template | {"healthcheck": template["healthcheck"] | _DB_HEALTH}

    compose: dict[str, Any] = {"name": source.project_name, "services": services}
    if databases:
        compose["volumes"] = {f"{database}-data": {} for database in databases}

    # PORT nastavuje docker-compose.yml každé službě zvlášť.
    variables = [item for item in result.environment if item.name != "PORT"]
    return [
        ConfigFile(COMPOSE_FILE, "".join(notes) + _yaml(compose)),
        *files,
        ConfigFile(ENV_EXAMPLE_FILE, _env_example(variables, bool(databases))),
    ]
