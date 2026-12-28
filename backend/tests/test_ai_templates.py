"""Testy souborů ke spuštění, které server skládá z výsledku analýzy."""

import os
import re
from pathlib import Path
from typing import Any, get_args

import pytest
import yaml

from app.modules.ai.fake import FAKE_RESULTS
from app.modules.ai.prompts import SYSTEM_PROMPT
from app.modules.ai.result import AnalysisResult, Database
from app.modules.ai.templates import (
    DATABASE_SERVICES,
    LOCAL_SECRET,
    ConfigSource,
    build_config,
)
from tests.test_ai_detection import make_project
from tests.test_ai_result import RESULT, SERVICE, VARIABLE

SNAPSHOTS = Path(__file__).parent / "snapshots"

BACKEND = SERVICE | {"name": "api", "path": "backend"}
FRONTEND = FAKE_RESULTS["react"]["services"][0] | {"path": "frontend"}
SECRET = {"name": "JWT_SECRET", "example": "", "description": "Podpis tokenů.", "is_secret": True}
DOCKERFILE = "FROM python:3.12\nCOPY . .\nEXPOSE 9000\nCMD python main.py\n"


def build(files: dict[str, Any] | None = None, **changes: Any) -> dict[str, str]:
    """Soubory konfigurace podle cesty. Bez změn má projekt jednu službu a žádnou databázi."""
    result = AnalysisResult.model_validate(
        RESULT
        | {"environment": [], "databases": [], "services": [SERVICE | {"path": ""}]}
        | changes
    )
    source = ConfigSource.from_project(make_project(files or {}))
    return {item.path: item.content for item in build_config(result, source)}


def compose(files: dict[str, str]) -> dict[str, Any]:
    return yaml.safe_load(files["docker-compose.yml"])


def env(*variables: dict[str, Any], databases: tuple[str, ...] = ()) -> str:
    files = build(environment=[VARIABLE | item for item in variables], databases=list(databases))
    return files[".env.example"]


# --- očekávané soubory ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "result"),
    [
        ("nodejs", FAKE_RESULTS["nodejs"]),
        ("python", FAKE_RESULTS["python"]),
        ("react", FAKE_RESULTS["react"]),
        (
            "fullstack_postgresql",
            RESULT
            | {
                "services": [BACKEND, FRONTEND],
                "environment": [
                    VARIABLE
                    | {
                        "name": "DATABASE_URL",
                        "example": "postgresql://app:app@postgresql:5432/app",
                        "description": "Adresa databáze.",
                    },
                    SECRET,
                ],
            },
        ),
    ],
)
def test_expected_files(name: str, result: dict[str, Any]) -> None:
    """Po záměrné změně šablon: smazat otisk a spustit s UPDATE_SNAPSHOTS=1."""
    files = build_config(AnalysisResult.model_validate(result), ConfigSource("devshare-jan_ukazka"))
    current = "\n".join(f"=== {item.path} ===\n{item.content}" for item in files)
    snapshot = SNAPSHOTS / f"config_{name}.txt"
    if os.environ.get("UPDATE_SNAPSHOTS") and not snapshot.exists():
        snapshot.write_text(current, encoding="utf-8")

    assert current == snapshot.read_text(encoding="utf-8")


def test_project_without_services_has_no_files() -> None:
    assert build(services=[], databases=["postgresql"]) == {}


# --- docker-compose.yml -----------------------------------------------------------------


def test_project_name_is_valid() -> None:
    project = make_project({})
    project.repo_owner, project.repo_name = "Jan_Novák", "Můj.Projekt--"

    name = ConfigSource.from_project(project).project_name

    assert re.fullmatch(r"[a-z0-9][a-z0-9_-]*[a-z0-9]", name)


@pytest.mark.parametrize("database", DATABASE_SERVICES)
def test_database_service(database: str) -> None:
    data = compose(build(databases=[database]))

    service = data["services"][database]
    assert "ports" not in service
    assert service["healthcheck"]["retries"] == 20
    [volume] = service["volumes"]
    assert volume.split(":")[0] in data["volumes"]
    assert data["services"]["api"]["depends_on"] == {database: {"condition": "service_healthy"}}


def test_databases_agree_with_prompt() -> None:
    """Adresy, které dostal Claude v zadání, musí odpovídat skutečným službám."""
    assert set(DATABASE_SERVICES) == set(get_args(Database)) - {"sqlite"}
    for name in DATABASE_SERVICES:
        assert re.search(rf"[@/]{name}:\d+", SYSTEM_PROMPT)


def test_sqlite_needs_no_service() -> None:
    data = compose(build(databases=["sqlite"]))

    assert list(data["services"]) == ["api"]
    assert "volumes" not in data
    assert "depends_on" not in data["services"]["api"]


@pytest.mark.parametrize(("port", "host_port"), [(5000, 5001), (7000, 7001)])
def test_ports_used_by_macos_are_avoided(port: int, host_port: int) -> None:
    data = compose(build(services=[SERVICE | {"port": port}]))

    [service] = data["services"].values()
    assert service["ports"][0].endswith(f":-{host_port}}}:{port}")


def test_ports_are_local_and_do_not_collide() -> None:
    ports = [8000, 8000, 80, 80, 65535, 65535, None]
    services = [SERVICE | {"name": f"s{i}", "port": port} for i, port in enumerate(ports)]

    data = compose(build(services=services))["services"]

    assert [data[f"s{i}"].get("ports") for i in range(len(ports))] == [
        ["127.0.0.1:${HOST_PORT_S0:-8000}:8000"],
        ["127.0.0.1:${HOST_PORT_S1:-8001}:8000"],
        ["127.0.0.1:${HOST_PORT_S2:-8080}:80"],
        ["127.0.0.1:${HOST_PORT_S3:-8081}:80"],
        ["127.0.0.1:${HOST_PORT_S4:-65535}:65535"],
        ["127.0.0.1:${HOST_PORT_S5:-1024}:65535"],
        None,
    ]
    assert data["s1"]["environment"] == {"PORT": "8000"}
    assert "environment" not in data["s6"]


def test_service_named_like_database_is_renamed() -> None:
    names = ["redis", "redis-app"]
    services = [SERVICE | {"name": name, "port": None} for name in names]

    files = build(services=services, databases=["redis"])

    assert list(compose(files)["services"]) == ["redis-app", "redis-app-app", "redis"]
    assert compose(files)["services"]["redis"]["image"] == "redis:8-alpine"
    assert {"Dockerfile.redis-app", "Dockerfile.redis-app-app"} <= files.keys()


def test_yaml_has_no_references() -> None:
    files = build(services=[BACKEND, FRONTEND], databases=list(DATABASE_SERVICES))

    assert not re.search(r"[&*]id\d", files["docker-compose.yml"])


# --- Dockerfile -------------------------------------------------------------------------


def test_dockerfile_of_service_in_folder() -> None:
    service = SERVICE | {"path": "Můj projekt/api", "build_command": "make", "port": None}

    assert build(services=[service])["Dockerfile"].splitlines() == [
        "FROM python:3.12-slim",
        "WORKDIR /app",
        "COPY . .",
        "WORKDIR /app/Můj projekt/api",
        "RUN pip install -r requirements.txt",
        "RUN make",
        "CMD uvicorn app.main:app --host 0.0.0.0",
    ]


@pytest.mark.parametrize(
    "command",
    [
        "--network=host id",
        "--mount=type=ssh id",
        "npm ci \\",
        "cat <<EOF",
        '["id"]',
        "$SHELL",
        "@x",
    ],
)
def test_command_is_not_interpreted_by_dockerfile(command: str) -> None:
    service = SERVICE | {"path": "", "install_command": command}

    [line] = [
        line
        for line in build(services=[service])["Dockerfile"].splitlines()
        if line.startswith("RUN")
    ]

    assert yaml.safe_load(line.removeprefix("RUN ")) == ["sh", "-c", command]


# --- vlastní Dockerfile -----------------------------------------------------------------


def own_used(files: dict[str, Any], **changes: Any) -> bool:
    return any("převzatý z repozitáře" in text for text in build(files, **changes).values())


def test_own_dockerfile_is_used() -> None:
    files = build({"backend/Dockerfile": DOCKERFILE}, services=[BACKEND, FRONTEND])

    assert files["Dockerfile.api"] == DOCKERFILE
    assert files["docker-compose.yml"].startswith(
        "# Dockerfile.api je převzatý z repozitáře (backend/Dockerfile).\nname:"
    )
    services = compose(files)["services"]
    # Dockerfile leží vedle složky repo, sestavuje se ze své původní složky.
    assert services["api"]["build"] == {
        "context": "./repo/backend",
        "dockerfile": "../../Dockerfile.api",
    }
    assert services["api"]["ports"] == ["127.0.0.1:${HOST_PORT_API:-9000}:9000"]
    assert services["web"]["build"]["context"] == "./repo"


def test_own_dockerfile_gets_unix_line_endings() -> None:
    assert build({"Dockerfile": DOCKERFILE.replace("\n", "\r\n")})["Dockerfile"] == DOCKERFILE


def test_build_folder_is_taken_from_own_compose() -> None:
    own_compose = (
        "services:\n  x:\n    build:\n      context: .\n      dockerfile: api/Dockerfile\n"
    )
    files = build(
        {"api/Dockerfile": DOCKERFILE, "docker-compose.yml": own_compose},
        services=[SERVICE | {"path": "api"}],
    )

    assert files["Dockerfile"] == DOCKERFILE
    assert compose(files)["services"]["api"]["build"]["context"] == "./repo"


def test_root_dockerfile_for_single_service_in_folder() -> None:
    files = {"Dockerfile": DOCKERFILE}

    assert own_used(files, services=[BACKEND])
    assert not own_used(files, services=[BACKEND, FRONTEND])


@pytest.mark.parametrize(
    "dockerfile",
    [
        "FROM node:24 AS build\nRUN x\nFROM nginx:1\nCOPY --from=build /a /b\n",
        "FROM node:24\n# komentář\nRUN a && \\\n  b\nENTRYPOINT x\n",
        "from node:24\ncmd x\n",
        "FROM --platform=linux/amd64 nginx:1\n",
    ],
)
def test_usable_dockerfile(dockerfile: str) -> None:
    assert own_used({"Dockerfile": dockerfile})


@pytest.mark.parametrize(
    "dockerfile",
    [
        "",
        "# FROM node:24\n# CMD x\n",
        "FROM node:24\nRUN x\n",
        "FROM node:24 AS a\nCMD x\nFROM node:24\nRUN y\n",
        "FROM node:24\nRUN --mount=type=secret,id=npm npm ci\nCMD x\n",
        "FROM node:24\nENV DB_PASSWORD=" + "Tajne-Heslo-42\nCMD x\n",
        "FROM\nCMD x\n",
        "FROM evil/miner\nCMD x\n",
        "FROM node:24\nRUN --network=host x\nCMD x\n",
        "FROM --platform=linux/amd64\nCMD x\n",
    ],
)
def test_unusable_dockerfile(dockerfile: str) -> None:
    files = build({"Dockerfile": dockerfile})

    assert files["Dockerfile"].startswith("FROM python:3.12-slim\n")


def test_truncated_dockerfile_is_not_used() -> None:
    project = make_project({"Dockerfile": DOCKERFILE})
    project.key_files[0]["truncated"] = True

    assert ConfigSource.from_project(project).dockerfiles == {}


@pytest.mark.parametrize(
    "build_section",
    [
        "{context: ., args: {TOKEN: x}}",
        "{context: ., target: dev}",
        "../jinam",
        "/etc",
        '"${SLOZKA}"',
        "{context: '$X', dockerfile: Dockerfile}",
    ],
)
def test_dockerfile_with_special_build_is_not_used(build_section: str) -> None:
    own_compose = f"services:\n  api:\n    build: {build_section}\n"
    files = {"Dockerfile": DOCKERFILE, "docker-compose.yml": own_compose}

    text = build(files)["docker-compose.yml"]

    # Buď se použije šablona, nebo Dockerfile z kořene; cizí cesta se do výsledku nedostane.
    assert yaml.safe_load(text)["services"]["api"]["build"]["context"] == "./repo"
    if "args" in build_section or "target" in build_section:
        assert "převzatý" not in text


@pytest.mark.parametrize(
    "own_compose",
    ["services: [", "- a", "services: 5", "services: {a: 1, b: {build: 5}}", "a: " + "[" * 5000],
)
def test_broken_own_compose_does_not_matter(own_compose: str) -> None:
    assert own_used({"Dockerfile": DOCKERFILE, "docker-compose.yml": own_compose})


def test_static_server_is_used_only_alone() -> None:
    """Nginx frontendu bývá nastavený na jména služeb z původního compose souboru."""
    files = {"frontend/Dockerfile": "FROM nginxinc/nginx-unprivileged:1\n"}

    assert own_used(files, services=[FRONTEND])
    assert not own_used(files, services=[BACKEND, FRONTEND])


@pytest.mark.parametrize(
    ("dockerfile", "port"),
    [
        ("FROM nginx:1\n", 80),
        ("FROM nginxinc/nginx-unprivileged:1\n", 8080),
        ("FROM nginxinc/nginx-unprivileged:1\nEXPOSE 9000\n", 9000),
    ],
)
def test_port_of_static_server(dockerfile: str, port: int) -> None:
    [service] = compose(build({"Dockerfile": dockerfile}))["services"].values()

    assert service["ports"][0].endswith(f":{port}")


def test_two_services_in_one_folder_use_templates() -> None:
    worker = SERVICE | {"name": "worker", "path": "backend", "port": None}

    assert not own_used({"backend/Dockerfile": DOCKERFILE}, services=[BACKEND, worker])


# --- .env.example -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "line"),
    [
        ("", "X="),
        ("http://localhost:3000/a?b=c&d=1,2", "X=http://localhost:3000/a?b=c&d=1,2"),
        ("a b", 'X="a b"'),
        ("#x", 'X="#x"'),
        ('$HOME "x" \\', 'X="\\$HOME \\"x\\" \\\\"'),
    ],
)
def test_env_value(value: str, line: str) -> None:
    assert env({"name": "X", "example": value}).splitlines()[-1] == line


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("JWT_SECRET", LOCAL_SECRET),
        ("SECRET_KEY", LOCAL_SECRET),
        ("DB_PASSWORD", "app"),
        ("PGPASSWORD", "app"),
        ("ADMIN_PASSWORD", LOCAL_SECRET),
        ("FIRST_SUPERUSER_PASSWORD", LOCAL_SECRET),
        ("SMTP_PASSWORD", ""),
        ("OPENAI_API_KEY", ""),
        ("GITHUB_CLIENT_SECRET", ""),
    ],
)
def test_secret_placeholder(name: str, value: str) -> None:
    text = env({"name": name, "example": "skutečné", "is_secret": True}, databases=("postgresql",))

    assert text.splitlines()[-1] == f"{name}={value}"
    assert ("DOPLŇTE" in text) == (value == "")
    assert "skutečné" not in text


def test_optional_value_does_not_stop_the_script() -> None:
    text = env({"name": "SENTRY_TOKEN", "is_secret": True, "is_required": False})

    assert "# Volitelné: " in text
    assert "DOPLŇTE" not in text
    assert text.endswith("SENTRY_TOKEN=\n")


def test_database_password_without_database_must_be_filled_in() -> None:
    assert env({"name": "DB_PASSWORD", "is_secret": True}).endswith("DB_PASSWORD=\n")


def test_port_is_set_only_in_compose() -> None:
    assert "PORT" not in env(VARIABLE)


def test_variable_without_description() -> None:
    assert env({"name": "X", "description": "", "example": "1"}).endswith("spuštění.\n\nX=1\n")
