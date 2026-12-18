"""Testy rozpoznání typu projektu na ukázkových repozitářích."""

import json
import time
from typing import Any

import pytest

from app.modules.ai.detection import DetectedApp, Detection, detect_project
from app.modules.ai.versions import NODE_VERSIONS, PYTHON_VERSIONS, pick_version
from app.modules.projects.models import Project


def make_project(
    files: dict[str, Any], *others: str, tree_truncated: bool = False, **fields: Any
) -> Project:
    """Projekt z klíčových souborů (slovník se uloží jako JSON) a dalších cest ve stromu."""
    contents = {
        path: json.dumps(content) if isinstance(content, dict) else content
        for path, content in files.items()
    }
    return Project(
        repo_url="https://github.com/jan/ukazka",
        repo_owner="jan",
        repo_name="ukazka",
        file_tree=[{"path": path, "type": "file", "size": 1} for path in [*contents, *others]],
        key_files=[{"path": path, "content": text} for path, text in contents.items()],
        tree_truncated=tree_truncated,
        **fields,
    )


def detect(files: dict[str, Any], *others: str, **fields: Any) -> Detection:
    return detect_project(make_project(files, *others, **fields))


def only_app(files: dict[str, Any], *others: str, **fields: Any) -> DetectedApp:
    detection = detect(files, *others, **fields)
    assert len(detection.apps) == 1
    return detection.apps[0]


def package(*dependencies: str, scripts: dict[str, str] | None = None, **fields: Any) -> dict:
    return {
        "scripts": {"start": "node index.js"} if scripts is None else scripts,
        "dependencies": dict.fromkeys(dependencies, "^1.0.0"),
    } | fields


VITE = {"dev": "vite", "build": "vite build"}


# --- celé projekty ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("files", "others", "expected"),
    [
        pytest.param(
            {"package.json": package("express", "pg", engines={"node": ">=20"})},
            ["package-lock.json", "index.js"],
            DetectedApp("", "nodejs", "Express", "npm", True, "24", 3000, True, "start"),
            id="express",
        ),
        pytest.param(
            {
                "package.json": package("react", "react-dom", "vite", scripts=VITE),
                "vite.config.ts": "export default { server: { port: 3001 } }",
                ".nvmrc": "v22.11.0\n",
            },
            ["pnpm-lock.yaml"],
            DetectedApp("", "react", "Vite", "pnpm", True, "22", 3001, False, "dev"),
            id="react-vite",
        ),
        pytest.param(
            {"package.json": package("react", "react-scripts", scripts={"start": "x"})},
            ["yarn.lock"],
            DetectedApp("", "react", "Create React App", "yarn", True, None, 3000, True, "start"),
            id="create-react-app",
        ),
        pytest.param(
            {"package.json": package("next", "react", scripts={"dev": "next dev -p 4000"})},
            [],
            DetectedApp("", "react", "Next.js", "npm", False, None, 4000, False, "dev"),
            id="next",
        ),
        pytest.param(
            {"requirements.txt": "fastapi==0.115\nuvicorn[standard]\n", ".python-version": "3.13"},
            ["app/main.py"],
            DetectedApp("", "python", "FastAPI", "pip", False, "3.13", 8000, True, "app/main.py"),
            id="fastapi",
        ),
        pytest.param(
            {
                "pyproject.toml": '[tool.poetry.dependencies]\npython = "^3.10"\nFlask = "*"\n',
                "Dockerfile": "FROM python:3.12\nEXPOSE 8080\n",
            },
            ["poetry.lock", "app.py"],
            DetectedApp("", "python", "Flask", "poetry", True, "3.12", 8080, False, "app.py"),
            id="flask-poetry",
        ),
        pytest.param(
            {
                "pyproject.toml": '[project]\nrequires-python = ">=3.13"\n'
                'dependencies = ["Django>=5", "psycopg[binary]"]\n',
                "manage.py": "",
            },
            ["uv.lock"],
            DetectedApp("", "python", "Django", "uv", True, "3.13", 8000, True, "manage.py"),
            id="django-uv",
        ),
        pytest.param(
            {
                "Pipfile": '[packages]\nstreamlit = "*"\n[requires]\npython_version = "3.11"\n',
                ".env.example": "PORT=9000\n",
            },
            ["Pipfile.lock", "main.py"],
            DetectedApp("", "python", "Streamlit", "pipenv", True, "3.11", 9000, False, "main.py"),
            id="streamlit-pipenv",
        ),
    ],
)
def test_single_app(files: dict[str, Any], others: list[str], expected: DetectedApp) -> None:
    detection = detect(files, *others)

    assert detection.apps == [expected]
    assert detection.project_type == expected.kind
    assert not detection.is_monorepo


def test_frontend_and_backend_in_folders() -> None:
    detection = detect(
        {
            "docker-compose.yml": "services:\n  db:\n    image: postgres:16\n",
            "backend/requirements.txt": "fastapi\nredis\n",
            "backend/Dockerfile": "EXPOSE 8001",
            "frontend/package.json": package("react", "vite", scripts=VITE),
        },
        "backend/main.py",
        "frontend/package-lock.json",
    )

    assert [(app.path, app.kind, app.port) for app in detection.apps] == [
        ("backend", "python", 8001),
        ("frontend", "react", 5173),
    ]
    assert detection.is_monorepo
    assert detection.databases == ["postgresql", "redis"]
    assert detection.dockerfiles == ["backend/Dockerfile"]
    assert detection.compose_files == ["docker-compose.yml"]


@pytest.mark.parametrize(
    ("root", "others", "truncated"),
    [
        (package(workspaces=["apps/*"]), [], False),
        (package(), ["pnpm-workspace.yaml"], False),
        # Ve zkráceném seznamu souborů pnpm-workspace.yaml chybí.
        (package(), [], True),
    ],
)
def test_workspace_root_is_not_an_app(root: dict, others: list[str], truncated: bool) -> None:
    root |= {"packageManager": "pnpm@11.1.0", "engines": {"node": "^22"}}
    detection = detect(
        {
            "package.json": root,
            "apps/api/package.json": package("fastify"),
            "apps/web/package.json": package("react", "vite", scripts=VITE),
            "packages/ui/package.json": package("react", scripts={"build": "tsc"}),
        },
        *others,
        tree_truncated=truncated,
    )

    assert [app.path for app in detection.apps] == ["apps/api", "apps/web"]
    # Správce balíčků a verzi Node.js určuje kořen.
    assert {(app.package_manager, app.version) for app in detection.apps} == {("pnpm", "22")}


def test_root_server_with_client_folder_are_two_apps() -> None:
    detection = detect(
        {
            "package.json": package("express"),
            "client/package.json": package("react", "vite", scripts=VITE),
        }
    )

    assert [(app.path, app.kind) for app in detection.apps] == [("", "nodejs"), ("client", "react")]


def test_server_without_start_script() -> None:
    """Např. služba result v dockersamples/example-voting-app."""
    app = only_app({"package.json": package("express", scripts={})}, "server.js")

    assert (app.kind, app.entry) == ("nodejs", "server.js")


def test_uv_lockfile_in_root_of_monorepo() -> None:
    """Např. fastapi/full-stack-fastapi-template."""
    app = only_app({"backend/pyproject.toml": '[project]\ndependencies = ["fastapi"]\n'}, "uv.lock")

    assert (app.path, app.package_manager, app.has_lockfile) == ("backend", "uv", True)


def test_python_has_priority_over_assets_in_same_folder() -> None:
    detection = detect(
        {
            "package.json": package("tailwindcss", scripts={"dev": "tailwindcss --watch"}),
            "requirements.txt": "django\n",
        },
        "manage.py",
    )

    assert detection.project_type == "python"


@pytest.mark.parametrize(
    "files",
    [
        {},
        {"README.md": "# Hra v Unity"},
        {"package.json": package("expo", "react-native", "react")},
        {"package.json": package("electron", "react", "vite", scripts=VITE)},
        # Soubory ve skrytých složkách k aplikaci nepatří.
        {".devcontainer/package.json": package("express")},
    ],
)
def test_unsupported_project(files: dict[str, Any]) -> None:
    detection = detect(files)

    assert detection.project_type == "other"
    assert detection.apps == []


def test_library_has_type_but_nothing_to_run() -> None:
    app = only_app({"pyproject.toml": '[project]\ndependencies = ["click"]\n'}, "typer/main.py")

    assert (app.kind, app.framework, app.entry, app.port) == ("python", None, None, None)


# --- podrobnosti ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("command", "port"),
    [
        ("vite --port 4001", 4001),
        ("vite --port=4002", 4002),
        ("PORT=4003 vite", 4003),
        ("vite --port 99999", 5173),
        ("vite", 5173),
    ],
)
def test_port_from_script(command: str, port: int) -> None:
    app = only_app({"package.json": package("react", "vite", scripts={"dev": command})})

    assert app.port == port


def test_frontend_ignores_port_of_production_dockerfile() -> None:
    """Dockerfile frontendu obvykle vystavuje port nginx, ne dev serveru."""
    app = only_app(
        {
            "package.json": package("react", "vite", scripts=VITE),
            "Dockerfile": "FROM nginx\nEXPOSE 80\n",
        }
    )

    assert (app.port, app.port_is_default) == (5173, True)


@pytest.mark.parametrize(
    ("files", "databases"),
    [
        ({"package.json": package("mongoose", "ioredis")}, ["mongodb", "redis"]),
        ({"package.json": package("mysql2", "better-sqlite3")}, ["mysql", "sqlite"]),
        ({"requirements.txt": "flask\nPsycopg2_Binary>=2\n"}, ["postgresql"]),
        ({"setup.py": "setup(install_requires=['flask', 'pymongo>=4'])"}, ["mongodb"]),
        ({"compose.yaml": "    image: 'postgis/postgis:16'\n"}, ["postgresql"]),
        ({"compose.yaml": "  image: docker.io/library/mariadb\n"}, ["mysql"]),
        ({"compose.yaml": "  image: mongo-express\n"}, []),
        ({".env.example": "URL=postgresql+psycopg://u:p@db/x\n"}, ["postgresql"]),
        ({".env.example": "URL=sqlite:///db.sqlite\n"}, ["sqlite"]),
        ({"README.md": "Používáme postgres://"}, []),
    ],
)
def test_databases(files: dict[str, Any], databases: list[str]) -> None:
    assert detect(files).databases == databases


@pytest.mark.parametrize(
    "files",
    [
        {"package.json": "{ rozbitý"},
        {"package.json": "[]"},
        {"package.json": "[" * 40_000},
        {"package.json": {"scripts": ["start"], "dependencies": "x", "engines": {"node": 20}}},
        {"package.json": {"packageManager": 5, "scripts": {"start": None}}},
        {"package.json": None},
        {"pyproject.toml": "[project\nname="},
        {"pyproject.toml": "a = " + "[" * 40_000},
        {"pyproject.toml": 'project = "x"\ntool = 5\n'},
        {"Pipfile": "packages = 1"},
        {"requirements.txt": "-r base.txt\n# komentář\n\n--index-url x\n"},
        {".env.example": "PORT=" + "9" * 5000, "package.json": package("express")},
    ],
)
def test_broken_files_do_not_fail(files: dict[str, Any]) -> None:
    detect(files)


def test_unfriendly_files_are_fast() -> None:
    """Soubory jsou cizí, regulární výrazy na nich nesmí zatuhnout."""
    size = 50_000
    files = {
        "package.json": package(
            "vite", scripts={"dev": " -p" * size}, engines={"node": "1" * size}
        ),
        "Dockerfile": "\n" * size,
        "docker-compose.yml": " " * size + "\n" * size + "image: " + "a/" * size,
        ".env.example": "\n" * size + "PORT" + " " * size,
        "vite.config.ts": "port" + " " * size,
        "setup.py": "python_requires" + " " * size,
        "requirements.txt": "a" * size,
    }

    started = time.perf_counter()
    detect(files)

    assert time.perf_counter() - started < 2


# --- verze ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("spec", "expected"),
    [
        (">=18", "24"),
        ("^20.11.0", "20"),
        ("~22.1", "22"),
        ("20.x", "20"),
        ("v22.11.0", "22"),
        ("18 || 20", "20"),
        (">=18 <21", "20"),
        ("18 - 20", "20"),
        (">24", "26"),
        ("<=20", "20"),
        ("lts/jod", "22"),
        ("16", "16"),
        ("^14 || ^16", "14"),
        # Z těchto požadavků konkrétní verze neplyne.
        ("<18", None),
        ("lts/*", None),
        ("*", None),
        ("", None),
        (None, None),
        ("1" * 1000, None),
    ],
)
def test_node_version(spec: str | None, expected: str | None) -> None:
    assert pick_version(spec, NODE_VERSIONS) == expected


@pytest.mark.parametrize(
    ("spec", "expected"),
    [
        (">=3.10", "3.12"),
        (">=3.13", "3.13"),
        (">=3.8,<3.12", "3.11"),
        ("<3.12", "3.11"),
        (">=3.12.4", "3.12"),
        (">3.12", "3.13"),
        ("^3.9", "3.12"),
        ("~=3.13", "3.13"),
        ("~=3.10.2", "3.10"),
        ("!=3.12.*, >=3.11", "3.13"),
        ("3.11.9", "3.11"),
        ("3", "3.12"),
        ("==3.7.*", "3.7"),
        ("3.12.1\n3.11.4\n", "3.12"),
    ],
)
def test_python_version(spec: str, expected: str) -> None:
    assert pick_version(spec, PYTHON_VERSIONS) == expected
