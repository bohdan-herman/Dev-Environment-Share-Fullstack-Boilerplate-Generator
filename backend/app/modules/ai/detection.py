"""Rozpoznání typu projektu ze souborů, bez AI.

Výsledek slouží jako nápověda v zadání pro AI a ke kontrole toho, co AI vrátí. Rozpoznání
čte jen soubory uložené u projektu a nikdy neskončí chybou – poškozený nebo oříznutý soubor
se bere, jako by nic neurčoval.
"""

import json
import re
import tomllib
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any, Literal

from app.modules.ai.versions import NODE_VERSIONS, PYTHON_VERSIONS, pick_version
from app.modules.projects.models import Project

AppKind = Literal["nodejs", "python", "react"]
ProjectType = Literal["nodejs", "python", "react", "other"]

# Závislost → výchozí port. Pořadí určuje přednost (Next.js používá i React atd.).
NODE_FRAMEWORKS: dict[str, tuple[str, int]] = {
    "next": ("Next.js", 3000),
    "nuxt": ("Nuxt", 3000),
    "@angular/core": ("Angular", 4200),
    "astro": ("Astro", 4321),
    "gatsby": ("Gatsby", 8000),
    "react-scripts": ("Create React App", 3000),
    "vite": ("Vite", 5173),
    "@nestjs/core": ("NestJS", 3000),
    "express": ("Express", 3000),
    "fastify": ("Fastify", 3000),
    "koa": ("Koa", 3000),
    "hono": ("Hono", 3000),
    "@hapi/hapi": ("hapi", 3000),
}
PYTHON_FRAMEWORKS: dict[str, tuple[str, int]] = {
    "django": ("Django", 8000),
    "fastapi": ("FastAPI", 8000),
    "flask": ("Flask", 5000),
    "streamlit": ("Streamlit", 8501),
    "gradio": ("Gradio", 7860),
    "starlette": ("Starlette", 8000),
    "tornado": ("Tornado", 8888),
}
# Frontend sestavovaný nástrojem – port určuje jeho dev server, ne Dockerfile (ten bývá pro nginx).
DEV_SERVERS = {"Next.js", "Nuxt", "Angular", "Astro", "Gatsby", "Create React App", "Vite"}
# Mobilní a desktopové aplikace v kontejneru spustit nejde.
NOT_WEB = {"expo", "react-native", "electron"}

DATABASES: dict[str, set[str]] = {
    "postgresql": {"pg", "postgres", "pg-promise", "psycopg", "psycopg2", "psycopg2-binary"}
    | {"psycopg-binary", "asyncpg", "@neondatabase/serverless"},
    "mysql": {"mysql", "mysql2", "mariadb", "pymysql", "mysqlclient", "aiomysql"}
    | {"mysql-connector-python"},
    "mongodb": {"mongodb", "mongoose", "pymongo", "motor", "mongoengine", "beanie"},
    "redis": {"redis", "ioredis", "bull", "bullmq", "connect-redis", "django-redis"},
    "sqlite": {"sqlite3", "better-sqlite3", "aiosqlite"},
}
_DATABASE_IMAGES = re.compile(
    r"^[ \t]*image:[ \t]*[\"']?(?:[\w.-]+/)*"
    # Pomocné nástroje jako mongo-express databází nejsou.
    r"(postgres|postgis|pgvector|mysql|mariadb|mongo|redis|valkey)(?![\w-])",
    re.MULTILINE,
)
_DATABASE_URLS = re.compile(
    r"\b(postgres|postgresql|mysql|mariadb|mongodb|redis|sqlite)(?:\+\w+)*://"
)
_DATABASE_ALIASES = {
    "postgres": "postgresql",
    "postgis": "postgresql",
    "pgvector": "postgresql",
    "mariadb": "mysql",
    "mongo": "mongodb",
    "valkey": "redis",
}

NODE_LOCKFILES = {
    "pnpm-lock.yaml": "pnpm",
    "yarn.lock": "yarn",
    "bun.lock": "bun",
    "bun.lockb": "bun",
    "package-lock.json": "npm",
}
PYTHON_MANIFESTS = ("requirements.txt", "pyproject.toml", "pipfile", "setup.py", "manage.py")
NODE_ENTRY_FILES = ("server.js", "index.js", "app.js", "src/server.js", "src/index.js")
PYTHON_ENTRY_FILES = ("manage.py", "main.py", "app.py", "app/main.py", "src/main.py", "run.py")
ENV_FILES = (".env.example", ".env.sample", ".env.template")
COMPOSE_FILES = ("docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml")


@dataclass(frozen=True)
class DetectedApp:
    """Jedna spustitelná část repozitáře."""

    # Složka v repozitáři, "" = kořen.
    path: str
    kind: AppKind
    framework: str | None
    package_manager: str
    has_lockfile: bool
    # Verze Node.js / Pythonu, None = projekt ji neurčuje.
    version: str | None
    port: int | None
    # Port projekt nikde neuvádí, je to výchozí port frameworku.
    port_is_default: bool
    # Skript z package.json, nebo vstupní soubor (server.js, app/main.py…).
    entry: str | None


@dataclass(frozen=True)
class Detection:
    project_type: ProjectType
    apps: list[DetectedApp] = field(default_factory=list)
    databases: list[str] = field(default_factory=list)
    dockerfiles: list[str] = field(default_factory=list)
    compose_files: list[str] = field(default_factory=list)

    @property
    def is_monorepo(self) -> bool:
        return len(self.apps) > 1


# --- Čtení souborů ------------------------------------------------------------------------


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _text(value: Any) -> str | None:
    return value if isinstance(value, str) else None


def _port(value: str | None) -> int | None:
    return int(value) if value and value.isdigit() and 1 <= int(value) <= 65535 else None


class _Files:
    """Soubory projektu. Názvy souborů se porovnávají bez ohledu na velikost písmen."""

    def __init__(self, project: Project) -> None:
        self.contents: dict[tuple[str, str], str] = {}
        self.key_paths: list[str] = []
        for item in project.key_files:
            path = PurePosixPath(item["path"])
            # Skryté složky (.devcontainer, .github…) k aplikaci nepatří.
            if any(part.startswith(".") for part in path.parts[:-1]):
                continue
            self.key_paths.append(item["path"])
            self.contents[self._key(path)] = item.get("content") or ""
        self.names = {
            self._key(PurePosixPath(item["path"]))
            for item in project.file_tree
            if item.get("type") == "file"
        } | set(self.contents)
        self.tree_truncated = bool(project.tree_truncated)

    @staticmethod
    def _key(path: PurePosixPath) -> tuple[str, str]:
        folder = str(path.parent)
        return ("" if folder == "." else folder), path.name.lower()

    def read(self, folder: str, *names: str) -> str:
        """Obsah prvního existujícího souboru, jinak prázdný text."""
        return next((text for name in names if (text := self.contents.get((folder, name)))), "")

    def exists(self, folder: str, name: str) -> bool:
        return self._key(PurePosixPath(folder, name)) in self.names

    def folders_with(self, *names: str) -> list[str]:
        folders = {folder for folder, name in self.contents if name in names}
        return sorted(folders, key=lambda folder: (folder.count("/") + bool(folder), folder))

    def paths_named(self, *names: str) -> list[str]:
        return [path for path in self.key_paths if PurePosixPath(path).name.lower() in names]


def _env_port(text: str) -> int | None:
    match = re.search(
        r"^[ \t]*(?:APP_|SERVER_)?PORT[ \t]*=[ \t]*[\"']?(\d{1,5})\b", text, re.MULTILINE
    )
    return _port(match.group(1)) if match else None


def _exposed_port(dockerfile: str) -> int | None:
    ports = re.findall(r"^[ \t]*EXPOSE[ \t]+(\d{1,5})\b", dockerfile, re.MULTILINE | re.IGNORECASE)
    return _port(ports[-1]) if ports else None


def _find_databases(dependencies: Iterable[str], texts: Iterable[str]) -> set[str]:
    names = set(dependencies)
    found = {database for database, packages in DATABASES.items() if packages & names}
    for text in texts:
        for name in _DATABASE_IMAGES.findall(text) + _DATABASE_URLS.findall(text):
            found.add(_DATABASE_ALIASES.get(name, name))
    return found


# --- Node.js a React ----------------------------------------------------------------------


@dataclass(frozen=True)
class _Package:
    folder: str
    scripts: dict[str, str]
    dependencies: set[str]
    package_manager: str | None
    node_version: str | None
    has_workspaces: bool
    # Soubor, kterým se server spustí, když v package.json není žádný skript.
    entry_file: str | None

    @property
    def framework(self) -> str | None:
        return next((name for name in NODE_FRAMEWORKS if name in self.dependencies), None)

    @property
    def is_app(self) -> bool:
        """Dá se spustit jako web? (Ne knihovna, mobilní nebo desktopová aplikace.)"""
        if NOT_WEB & self.dependencies:
            return False
        if {"start", "dev", "serve"} & self.scripts.keys():
            return True
        known = NODE_FRAMEWORKS.get(self.framework or "")
        return known is not None and known[0] not in DEV_SERVERS and self.entry_file is not None


def _read_package(files: _Files, folder: str) -> _Package:
    try:
        data = _dict(json.loads(files.read(folder, "package.json")))
    except (ValueError, RecursionError):
        data = {}
    return _Package(
        folder=folder,
        scripts={k: v for k, v in _dict(data.get("scripts")).items() if isinstance(v, str)},
        dependencies={*_dict(data.get("dependencies")), *_dict(data.get("devDependencies"))},
        package_manager=(_text(data.get("packageManager")) or "").split("@")[0] or None,
        node_version=files.read(folder, ".nvmrc").strip()
        or _text(_dict(data.get("engines")).get("node")),
        has_workspaces=bool(data.get("workspaces")) or files.exists(folder, "pnpm-workspace.yaml"),
        entry_file=next((name for name in NODE_ENTRY_FILES if files.exists(folder, name)), None),
    )


def _node_port(files: _Files, package: _Package, script: str | None) -> int | None:
    if script:
        command = package.scripts[script]
        match = re.search(r"(?:--port[ =]|\s-p[ =]?|\bPORT=)(\d{1,5})\b", command)
        if match:
            return _port(match.group(1))
    config = files.read(package.folder, "vite.config.ts", "vite.config.js")
    match = re.search(r"\bport\s*:\s*(\d{1,5})\b", config)
    if match and package.framework == "vite":
        return _port(match.group(1))
    return _env_port(files.read(package.folder, *ENV_FILES))


def _detect_node_app(files: _Files, package: _Package, root: _Package | None) -> DetectedApp:
    known = NODE_FRAMEWORKS.get(package.framework or "")
    framework = known[0] if known else None
    # Dev server frontendu má přednost, server se spouští přes start.
    order = ("dev", "start", "serve") if framework in DEV_SERVERS else ("start", "dev", "serve")
    script = next((name for name in order if name in package.scripts), None)

    port = _node_port(files, package, script)
    if port is None and framework not in DEV_SERVERS:
        port = _exposed_port(files.read(package.folder, "dockerfile"))

    # V monorepu bývá zámek závislostí i verze Node.js jen v kořeni.
    folders = [package.folder] + ([""] if package.folder and root else [])
    lockfile = next(
        (name for folder in folders for name in NODE_LOCKFILES if files.exists(folder, name)), None
    )
    manager = package.package_manager or (root.package_manager if root else None)
    if manager not in NODE_LOCKFILES.values():
        manager = NODE_LOCKFILES[lockfile] if lockfile else "npm"
    version = package.node_version or (root.node_version if root else None)
    is_react = "react" in package.dependencies and (framework is None or framework in DEV_SERVERS)
    return DetectedApp(
        path=package.folder,
        kind="react" if is_react else "nodejs",
        framework=framework,
        package_manager=manager,
        has_lockfile=lockfile is not None,
        version=pick_version(version, NODE_VERSIONS),
        port=port or (known[1] if known else None),
        port_is_default=port is None and known is not None,
        entry=script or package.entry_file,
    )


# --- Python -------------------------------------------------------------------------------


def _requirement_name(line: str) -> str | None:
    """Název balíčku z řádku requirements.txt nebo z pyproject.toml (PEP 508)."""
    match = re.match(r"\s*([A-Za-z0-9][\w.-]*)", line)
    return re.sub(r"[_.]+", "-", match.group(1)).lower() if match else None


def _toml(text: str) -> dict[str, Any]:
    try:
        return tomllib.loads(text)
    except (ValueError, RecursionError):
        return {}


def _python_dependencies(files: _Files, folder: str) -> set[str]:
    lines = files.read(folder, "requirements.txt").splitlines()
    pyproject = _toml(files.read(folder, "pyproject.toml"))
    declared = _dict(pyproject.get("project")).get("dependencies")
    if isinstance(declared, list):
        lines += [item for item in declared if isinstance(item, str)]
    lines += _dict(_dict(_dict(pyproject.get("tool")).get("poetry")).get("dependencies"))
    lines += _dict(_toml(files.read(folder, "pipfile")).get("packages"))
    # setup.py je program, čtou se z něj jen názvy v uvozovkách.
    lines += re.findall(r"[\"']([\w.-]+)", files.read(folder, "setup.py"))
    return {name for line in lines if (name := _requirement_name(line))}


def _python_version(files: _Files, folder: str) -> str | None:
    pyproject = _toml(files.read(folder, "pyproject.toml"))
    poetry = _dict(_dict(_dict(pyproject.get("tool")).get("poetry")).get("dependencies"))
    pipfile = _dict(_toml(files.read(folder, "pipfile")).get("requires"))
    setup = re.search(
        r"python_requires\s*=\s*[\"']([^\"']+)",
        files.read(folder, "setup.py") + files.read(folder, "setup.cfg"),
    )
    candidates = (
        files.read(folder, ".python-version") or files.read("", ".python-version"),
        _text(_dict(pyproject.get("project")).get("requires-python")),
        _text(poetry.get("python")),
        _text(pipfile.get("python_version")),
        setup.group(1) if setup else None,
    )
    return next(
        (version for spec in candidates if (version := pick_version(spec, PYTHON_VERSIONS))), None
    )


def _python_manager(files: _Files, folder: str) -> tuple[str, bool]:
    """Správce balíčků a zda má projekt zámek závislostí. requirements.txt má přednost."""
    if files.exists(folder, "requirements.txt"):
        return "pip", False
    if folder and files.exists("", "uv.lock") and not files.exists(folder, "poetry.lock"):
        # Monorepo spravované nástrojem uv má jeden společný zámek v kořeni.
        return "uv", True
    pyproject = _toml(files.read(folder, "pyproject.toml"))
    for manager, lockfile, used in (
        ("uv", "uv.lock", False),
        ("poetry", "poetry.lock", "poetry" in _dict(pyproject.get("tool"))),
        ("pipenv", "pipfile.lock", files.exists(folder, "pipfile")),
    ):
        if files.exists(folder, lockfile) or used:
            return manager, files.exists(folder, lockfile)
    return "pip", False


def _detect_python_app(files: _Files, folder: str) -> DetectedApp:
    dependencies = _python_dependencies(files, folder)
    known = next(
        (PYTHON_FRAMEWORKS[name] for name in PYTHON_FRAMEWORKS if name in dependencies), None
    )
    if known is None and files.exists(folder, "manage.py"):
        known = PYTHON_FRAMEWORKS["django"]
    manager, has_lockfile = _python_manager(files, folder)
    port = _env_port(files.read(folder, *ENV_FILES)) or _exposed_port(
        files.read(folder, "dockerfile")
    )
    return DetectedApp(
        path=folder,
        kind="python",
        framework=known[0] if known else None,
        package_manager=manager,
        has_lockfile=has_lockfile,
        version=_python_version(files, folder),
        port=port or (known[1] if known else None),
        port_is_default=port is None and known is not None,
        entry=next((name for name in PYTHON_ENTRY_FILES if files.exists(folder, name)), None),
    )


# --- Celý projekt -------------------------------------------------------------------------


def _find_apps(files: _Files) -> list[DetectedApp]:
    packages = [_read_package(files, folder) for folder in files.folders_with("package.json")]
    root = next((package for package in packages if not package.folder), None)
    node = [package for package in packages if package.is_app]
    # Ve zkráceném seznamu souborů nemusí být pnpm-workspace.yaml vidět.
    is_workspace = root and (
        root.has_workspaces or (files.tree_truncated and root.framework is None)
    )
    if is_workspace and any(package.folder for package in node):
        # Kořen monorepa jen spouští ostatní balíčky.
        node = [package for package in node if package.folder]

    python = [_detect_python_app(files, folder) for folder in files.folders_with(*PYTHON_MANIFESTS)]
    runnable = [app for app in python if app.framework or app.entry]

    apps = [_detect_node_app(files, package, root) for package in node] + runnable
    if not apps:
        # Nic zjevně spustitelného – aspoň určíme, o jaký typ jde (např. knihovna).
        libraries = [package for package in packages if not NOT_WEB & package.dependencies]
        apps = python[:1] or [_detect_node_app(files, item, root) for item in libraries[:1]]
    # V jedné složce má přednost Python – package.json u něj obvykle jen sestavuje styly.
    return sorted(
        apps, key=lambda app: (app.path.count("/") + bool(app.path), app.path, app.kind != "python")
    )


def detect_project(project: Project) -> Detection:
    """Rozpozná typ projektu, jeho části a databáze z uložených souborů."""
    files = _Files(project)
    apps = _find_apps(files)

    dependencies: set[str] = set()
    for app in apps:
        dependencies |= _read_package(files, app.path).dependencies
        dependencies |= _python_dependencies(files, app.path)
    texts = [
        text for (_, name), text in files.contents.items() if name in ENV_FILES + COMPOSE_FILES
    ]
    found = _find_databases(dependencies, texts)
    return Detection(
        project_type=apps[0].kind if apps else "other",
        apps=apps,
        databases=[name for name in DATABASES if name in found],
        dockerfiles=files.paths_named("dockerfile"),
        compose_files=files.paths_named(*COMPOSE_FILES),
    )
