"""Testy bezpečnostní kontroly souborů ke spuštění.

Každé pravidlo má případ, který ho poruší. Kontrolují se rovnou texty souborů, takže testy
platí stejně pro šablony, převzatý Dockerfile i ruční úpravy.
"""

import re
import time
import tracemalloc
from typing import Any

import pytest
import yaml

from app.modules.ai.checks import repo_folders
from app.modules.ai.fake import FAKE_RESULTS
from app.modules.ai.result import AnalysisResult
from app.modules.ai.security import (
    MAX_FILE_LENGTH,
    ConfigFile,
    UnsafeConfigError,
    config_problems,
    docker_project_name,
    dockerfile_problems,
    is_allowed_image,
    require_safe_config,
)
from app.modules.ai.templates import DATABASE_SERVICES, ConfigSource, build_config
from tests.test_ai_detection import make_project
from tests.test_ai_result import RESULT, SERVICE, VARIABLE

FOLDERS = frozenset({".", "backend", "repository"})
NAME = "devshare-jan_ukazka"
DOCKERFILE = "FROM python:3.12-slim\nCOPY . .\nCMD python main.py\n"
SERVICE_YAML: dict[str, Any] = {
    "build": {"context": "./repo", "dockerfile": "../Dockerfile"},
    "ports": ["127.0.0.1:${HOST_PORT_API:-8000}:8000"],
}
# Skládané z částí, aby je nehlásily nástroje hledající klíče v repozitáři.
GITHUB_TOKEN = "ghp_" + "a1B2" * 9
RANDOM = "k9Xw3" * 5


def messages(compose: Any = None, dockerfile: str = DOCKERFILE, env: str = "") -> str:
    """Text všech problémů. Compose jde zadat jako text nebo jako data."""
    if compose is None:
        compose = {"services": {"api": SERVICE_YAML}}
    text = compose if isinstance(compose, str) else yaml.safe_dump({"name": NAME} | compose)
    files = [
        ConfigFile("docker-compose.yml", text),
        ConfigFile("Dockerfile", dockerfile),
        ConfigFile(".env.example", env),
    ]
    return "\n".join(
        f"{item.path}: {item.message}" for item in config_problems(files, FOLDERS, NAME)
    )


def service(**changes: Any) -> str:
    return messages({"services": {"api": SERVICE_YAML | changes}, "volumes": {"data": None}})


# --- co projít má -----------------------------------------------------------------------


def test_minimal_config_is_safe() -> None:
    assert messages() == ""


@pytest.mark.parametrize("name", ["nodejs", "python", "react"])
def test_templates_are_safe(name: str) -> None:
    files = build_config(AnalysisResult.model_validate(FAKE_RESULTS[name]), ConfigSource(NAME))

    assert files
    assert config_problems(files, FOLDERS, NAME) == []


def test_everything_from_templates_is_safe() -> None:
    """Všechny databáze, vlastní Dockerfile a nepříjemné hodnoty najednou."""
    project = make_project({"backend/Dockerfile": DOCKERFILE})
    variables = [
        {"name": "JWT_SECRET", "is_secret": True},
        {"name": "DB_PASSWORD", "is_secret": True},
        {"name": "DATABASE_URL", "example": "postgresql://app:app@postgresql:5432/app"},
        {"name": "DIVNE", "example": "$HOME ${X} \"a\" 'b' \\ # c\\"},
        {"name": "UVOZOVKA", "example": "'a"},
        {"name": "COMPOSE_FILE", "example": "repo/evil.yml"},
        {"name": "DOCKER_HOST", "example": "tcp://evil:2375"},
        {"name": "NENI_TAJNA", "example": GITHUB_TOKEN},
        {"name": "SESSION_SECRET", "example": RANDOM},
    ]
    result = AnalysisResult.model_validate(
        RESULT
        | {
            "services": [
                SERVICE | {"path": "backend"},
                SERVICE | {"name": "web", "path": "", "install_command": "echo $HOME <<x"},
            ],
            "databases": list(DATABASE_SERVICES),
            "environment": [VARIABLE | {"description": "x"} | item for item in variables],
        }
    )

    files = build_config(result, ConfigSource.from_project(project))

    assert config_problems(files, repo_folders(project), NAME) == []
    text = "".join(item.content for item in files)
    assert DOCKERFILE in text
    for forbidden in (GITHUB_TOKEN, RANDOM, "COMPOSE_FILE", "DOCKER_HOST"):
        assert forbidden not in text


@pytest.mark.parametrize(
    "changes",
    [
        {"build": {"context": "./repo/backend", "dockerfile": "../../Dockerfile"}},
        {"build": {"context": "repo", "dockerfile": "../Dockerfile", "target": "dev"}},
        {"volumes": ["data:/data", "data:/jinam:ro"]},
        {"ports": ["127.0.0.1:3000:3000", "127.0.0.1:53:53/udp"]},
        {"env_file": ".env"},
        {"env_file": [{"path": "./.env", "required": False}]},
        {"environment": ["A=1", "B="]},
        {"environment": {"A": 1, "B": "", "C": True}},
        {"command": "echo $$HOME"},
    ],
)
def test_harmless_edits(changes: dict[str, Any]) -> None:
    assert service(**changes) == ""


# --- docker-compose.yml -----------------------------------------------------------------


@pytest.mark.parametrize(
    "key",
    [
        *("privileged", "cap_add", "devices", "pid", "ipc", "userns_mode", "cgroup_parent"),
        *("network_mode", "networks", "extends", "volumes_from", "secrets", "configs"),
        *("extra_hosts", "device_cgroup_rules", "gpus", "develop", "post_start", "x-neco"),
    ],
)
def test_unknown_service_settings(key: str) -> None:
    assert f"Nastavení „{key}“ není povolené." in service(**{key: "host"})


@pytest.mark.parametrize("key", ["include", "networks", "secrets", "configs", "x-neco"])
def test_unknown_sections(key: str) -> None:
    assert "není povolená" in messages({"services": {"api": SERVICE_YAML}, key: {}})


@pytest.mark.parametrize(
    "volume",
    [
        "/var/run/docker.sock:/var/run/docker.sock",
        "/:/host",
        "./repo:/app",
        "~/.ssh:/ssh",
        "../:/x",
        "C:\\:/c",
        "neznamy:/data",
        "data:/data:ro:x",
        "${HOME}:/x",
        "/data",
        {"type": "bind", "source": "/", "target": "/host"},
        5,
    ],
)
def test_host_folders(volume: Any) -> None:
    assert "Svazek" in service(volumes=[volume])


def test_volume_cannot_point_to_host_folder() -> None:
    bind = {"driver_opts": {"type": "none", "o": "bind", "device": "/"}}
    data = {"services": {"api": SERVICE_YAML}, "volumes": {"data": bind}}

    assert "nesmí mít žádné nastavení" in messages(data)
    assert "nesmí mít žádné nastavení" in messages(data | {"volumes": ["data"]})


@pytest.mark.parametrize(
    "port",
    [
        8000,
        "8000",
        "8000:8000",
        "0.0.0.0:8000:8000",
        "[::]:8000:8000",
        "127.0.0.1:8000-8010:8000",
        "127.0.0.10:80:80",
        "127.0.0.1:${PORT}:80",
        "127.0.0.1:${HOST_PORT_A:-${X}}:80",
        "127.0.0.1:80:80\n0.0.0.0:80:80",
        {"target": 80, "published": 80},
    ],
)
def test_ports_must_be_local(port: Any) -> None:
    assert "jen z tohoto počítače" in service(ports=[port])


@pytest.mark.parametrize("key", ["ports", "volumes", "security_opt"])
def test_lists_must_be_lists(key: str) -> None:
    assert f"{key} musí být seznam" in service(**{key: {"a": "b"}})


def test_security_opt() -> None:
    assert service(security_opt=["no-new-privileges:true"]) == ""
    assert "security_opt" in service(security_opt=["seccomp:unconfined"])


@pytest.mark.parametrize(
    "context",
    [
        *(".", "/", "..", "./repo/..", "./repo/../..", "~", "https://github.com/a/b.git"),
        # Odkaz (symlink) v repozitáři není složka, sestavení by četlo soubory počítače.
        *("./repo/odkaz", "./repo/odkaz/../backend", "./repository", "./backend", "${HOME}"),
    ],
)
def test_build_folder(context: str) -> None:
    assert "v repozitáři (./repo) není" in service(
        build={"context": context, "dockerfile": "../Dockerfile"}
    )


@pytest.mark.parametrize(
    "build",
    [
        "./repo",
        {"context": "./repo"},
        {"context": "./repo", "dockerfile": "Dockerfile"},
        {"context": "./repo", "dockerfile": "/etc/passwd"},
        {"context": "./repo", "dockerfile": "../../Dockerfile"},
        {"context": "./repo", "dockerfile": "odkaz/../../Dockerfile"},
    ],
)
def test_only_checked_dockerfile_can_be_used(build: Any) -> None:
    assert "není mezi soubory konfigurace" in service(build=build)


@pytest.mark.parametrize(
    "build",
    [
        5,
        None,
        {"context": 5},
        {"context": "./repo", "dockerfile_inline": "FROM x"},
        {"context": "./repo", "network": "host"},
        {"context": "./repo", "additional_contexts": {"a": "/"}},
        {"context": "./repo", "privileged": True},
    ],
)
def test_build_settings(build: Any) -> None:
    assert "build smí" in service(build=build) or "musí být text" in service(build=build)


def test_image_or_build() -> None:
    assert "buď image, nebo build" in service(image="node:24")
    assert "buď image, nebo build" in messages({"services": {"api": {}}})
    assert "na seznamu povolených" in messages({"services": {"api": {"image": "evil/miner"}}})
    assert messages({"services": {"api": {"image": "postgres:17-alpine"}}}) == ""


@pytest.mark.parametrize(
    "environment", [{"AWS_KEY": None}, ["AWS_KEY"], {"A": "${AWS_KEY}"}, ["A=$AWS_KEY"]]
)
def test_values_are_not_taken_from_host(environment: Any) -> None:
    text = service(environment=environment)

    assert "z vašeho počítače" in text or "nesmí obsahovat proměnné" in text


@pytest.mark.parametrize(
    ("key", "value"),
    [("command", "echo $HOME"), ("healthcheck", {"test": ["CMD", "${X}"]}), ("user", "$$$X")],
)
def test_variables_are_not_replaced(key: str, value: Any) -> None:
    assert "nesmí obsahovat proměnné" in service(**{key: value})


@pytest.mark.parametrize("env_file", ["/etc/passwd", "repo/.env", [".env", "x"], {"path": "x"}, 5])
def test_env_file(env_file: Any) -> None:
    assert "env_file smí být jen .env" in service(env_file=env_file)


@pytest.mark.parametrize("environment", ["A=1", 5])
def test_environment_must_be_list(environment: Any) -> None:
    assert "musí být seznam" in service(environment=environment)


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("services: [", "není platný YAML (řádek 1)"),
        ("", "Chybí seznam služeb"),
        ("- a", "Chybí seznam služeb"),
        ("services: {}", "Chybí seznam služeb"),
        ("services: {a: 5}", "musí mít nastavení"),
        ("services: {a: &x {image: node}, b: *x}", "Odkazy"),
        ("services: {a: {image: node, command: !!binary JHtYfQ==}}", "Značky"),
        ("services: {a: {image: node, <<: {privileged: true}}}", "„privileged“"),
        ("services: {a: {image: node}}\n---\nservices: {}", "není platný YAML"),
        ("services: {a: {image: node, user: 2026-99-99}}", "neplatnou hodnotu"),
        ("a: " + "[" * 5000, "vnořených"),
        ("services: {a: {image: node, user: 0x" + "f" * 9000 + "}}", "dlouhé hodnoty"),
        ("name: ../x\nservices: {a: {image: node}}", "Název projektu"),
    ],
)
def test_tricky_yaml(text: str, message: str) -> None:
    assert message in messages(text)


# --- image ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "image",
    [
        *("node", "node:24-alpine", "docker.io/library/node:24", "library/python:3.12"),
        *("oven/bun:1", "docker.io/oven/bun:1", "node:24@sha256:" + "a" * 64),
        *("ghcr.io/astral-sh/uv:python3.12-alpine",),
    ],
)
def test_allowed_image(image: str) -> None:
    assert is_allowed_image(image)


@pytest.mark.parametrize(
    "image",
    [
        *("", "evil/node:24", "node.evil.com/x", "evil.com/library/node", "nodejs", "node:"),
        *("node:5000/evil", "node/evil", "docker.io/evil/node", "node:24\n", "node:$X"),
        *("library/oven/bun", "NODE", "node@sha256:abc", "docker:dind"),
    ],
)
def test_forbidden_image(image: str) -> None:
    assert not is_allowed_image(image)


# --- Dockerfile -------------------------------------------------------------------------


@pytest.mark.parametrize(
    "dockerfile",
    [
        "# syntax=docker/dockerfile:1.7\n# escape=\\\nFROM node:24\nRUN a \\\n  && b\nCMD x",
        "ARG V=24\nARG T=${V}-alpine\nFROM --platform=$BUILDPLATFORM node:$T AS a\nCMD x",
        'ARG V="24"\nFROM node:${V}\nCMD x',
        "FROM node:${V:-24}\nCMD x",
        "FROM node:24 AS build\nRUN --mount=type=cache,target=/root/.npm npm ci\n"
        "FROM nginx:1\nCOPY --from=build --chown=1:1 /a /b\nCOPY --from=0 /a /b",
        "FROM node:24\nCOPY --from=ghcr.io/astral-sh/uv:0.9 /uv /bin/",
        "\ufeff# syntax=docker/dockerfile:1\nFROM node:24\nRUN a \\\n\n  && b\nCMD x",
        "ARG V=24\nARG V\nFROM node:$V\nCMD x",
        'FROM node:24\r\nRUN ["sh", "-c", "cat <<EOF"]\r\nRUN echo $((1<<3)) > x\r\n',
    ],
)
def test_safe_dockerfile(dockerfile: str) -> None:
    assert dockerfile_problems(dockerfile) == []


@pytest.mark.parametrize(
    ("dockerfile", "message"),
    [
        ("", "Chybí instrukce FROM"),
        ("FROM", "Image „“"),
        ("FROM evil/miner", "evil/miner"),
        ("FROM node:24\nFROM evil/miner", "evil/miner"),
        ("FROM $BASE", "$BASE"),
        ("ARG B=evil/x\nFROM ${B}", "evil/x"),
        ("ARG T=5000/evil\nFROM node:$T", "node:5000/evil"),
        ('ARG B=node\nARG "B=evil"\nFROM $B', "Nepovolená hodnota ARG"),
        ("FROM node\nCOPY --from=evil/x /a /b", "evil/x"),
        ("FROM node\nCOPY --from=$X /a /b", "Nepovolená volba"),
        ("FROM node\nRUN --mount=type=bind,from=evil/x,target=/a b", "evil/x"),
        ("FROM node\nRUN --mount=type=bind,FROM=evil/x,target=/a b", "evil/x"),
        ("FROM node\nRUN --mount=type=ssh a", "Nepovolená volba"),
        ("FROM node\nRUN --mount=type=secret,id=a a", "Nepovolená volba"),
        ("FROM node\nRUN --network=host a", "Nepovolená volba"),
        ("FROM node\nRUN --security=insecure a", "Nepovolená volba"),
        ("FROM node\nRUN \\\n--security=insecure a", "Nepovolená volba"),
        ("FROM node\nONBUILD RUN a", "ONBUILD"),
        ("FROM node\nNECO a", "NECO"),
        ("# syntax=evil/frontend\nFROM node", "Nepovolená syntaxe"),
        ("//syntax = evil/frontend\nFROM node", "Nepovolená syntaxe"),
        ('{"syntax": "evil/frontend"}\nFROM node', "nemá tvar"),
        ("# escape=`\nFROM node", "escape"),
        ("FROM node\nRUN cat <<EOF\nEOF", "Víceřádkový vstup"),
        ("FROM node\nCOPY <<-'E' /a\nE", "Víceřádkový vstup"),
        # Dvě lomítka nejsou pokračování řádku, druhý FROM proto Docker opravdu provede.
        ("FROM node\nRUN a \\\\\nFROM evil/miner", "evil/miner"),
        ("FROM node\nRUN a \\\n# komentář \\\n&& b\nFROM evil/miner", "evil/miner"),
        # Řádky se spojují bez mezery a prázdný řádek pokračování neukončí.
        ("FROM python\\\n.evil.com/miner", "python.evil.com/miner"),
        ("FROM node\nCOPY --from=node\\\n.evil.com/x /a /b", "node.evil.com/x"),
        ("ARG B=node\nARG Z \\\n\nFROM node\nARG B=evil/miner\nFROM $B", "evil/miner"),
        ("ARG B=evil/miner\nARG B\nFROM ${B:-node}", "evil/miner"),
        ("\ufeff# syntax=evil/frontend\nFROM node", "Nepovolená syntaxe"),
        # Hranatá závorka, která není platný JSON, je obyčejný příkaz.
        ("FROM node\nRUN [ 1 ] && cat <<USER\nUSER", "Víceřádkový vstup"),
        ("FROM node AS evil/miner\nFROM evil/miner", "Neplatný název části"),
    ],
)
def test_unsafe_dockerfile(dockerfile: str, message: str) -> None:
    assert message in "\n".join(dockerfile_problems(dockerfile))
    assert message in messages(dockerfile=dockerfile)


# --- .env.example -----------------------------------------------------------------------


@pytest.mark.parametrize(
    "line",
    [
        *("", "  # $HOME", "A=", "A=b c # d", "A='$HOME'", 'A="\\$HOME \\"x\\" \\\\"', "A=it's"),
        *("HOST_PORT_API=3001", "API_KEY=", "JWT_SECRET=jen-pro-mistni-spusteni-zmente-me"),
        *("DATABASE_URL=postgresql://app:app@postgresql:5432/app", "A=" + RANDOM),
    ],
)
def test_safe_env(line: str) -> None:
    assert messages(env=f"X=1\n{line}\r\nY=2\n") == ""


@pytest.mark.parametrize(
    ("line", "message"),
    [
        ("AWS_KEY", "tvar NAZEV=hodnota"),
        ("A: b", "tvar NAZEV=hodnota"),
        ("export A=b", "tvar NAZEV=hodnota"),
        ("A=$AWS_KEY", "tvar NAZEV=hodnota"),
        ('A="${AWS_KEY}"', "tvar NAZEV=hodnota"),
        # Uvozovka po mezeře by začala hodnotu přes několik řádků.
        ('A= "b', "tvar NAZEV=hodnota"),
        ("A='b\\'", "tvar NAZEV=hodnota"),
        ("COMPOSE_FILE=repo/evil.yml", "mění nastavení Dockeru"),
        ("DOCKER_HOST=tcp://x", "mění nastavení Dockeru"),
        ("HOST_PORT_API=0.0.0.0:80", "číslo portu"),
        (f"JWT_SECRET={RANDOM}", "skutečná tajná hodnota"),
        (f'JWT_SECRET="{RANDOM}"', "skutečná tajná hodnota"),
        (f"DATABASE_URL=postgresql://app:{RANDOM}@db.example.com/app", "skutečná tajná hodnota"),
        (f"A={GITHUB_TOKEN}", "skutečný klíč nebo token"),
        (f"# {GITHUB_TOKEN}", "skutečný klíč nebo token"),
    ],
)
def test_unsafe_env(line: str, message: str) -> None:
    text = messages(env=f"X=1\n{line}\n")

    assert text.startswith(".env.example: ")
    assert message in text


@pytest.mark.parametrize("name", ["docker-compose.yml", "Dockerfile"])
def test_real_secret_in_other_files(name: str) -> None:
    comment = f"# {GITHUB_TOKEN}\n"
    texts = {
        "docker-compose.yml": messages(
            comment + yaml.safe_dump({"name": NAME, "services": {"api": SERVICE_YAML}})
        ),
        "Dockerfile": messages(dockerfile=comment + DOCKERFILE),
    }

    assert texts[name] == f"{name}: Soubor obsahuje skutečný klíč nebo token."


def test_real_secret_in_environment() -> None:
    assert "skutečná tajná hodnota" in service(environment={"DB_PASSWORD": RANDOM})
    assert "skutečná tajná hodnota" in service(environment=[f"DB_PASSWORD={RANDOM}"])


# --- celá konfigurace -------------------------------------------------------------------


@pytest.mark.parametrize(
    "path",
    [
        *("docker-compose.override.yml", "compose.yaml", ".env", "start.sh", "../Dockerfile"),
        *("Dockerfile.", "Dockerfile.a/b", "repo/Dockerfile", "", ".env.example\n"),
    ],
)
def test_unexpected_file(path: str) -> None:
    compose = yaml.safe_dump({"name": NAME, "services": {"api": {"image": "node"}}})
    files = [ConfigFile("docker-compose.yml", compose), ConfigFile(path, "")]

    assert [item.message for item in config_problems(files, FOLDERS, NAME)] == [
        "Tento soubor do konfigurace nepatří."
    ]


def test_file_limits() -> None:
    compose = ConfigFile("docker-compose.yml", f"name: {NAME}\nservices: {{a: {{image: node}}}}")

    def text(*files: ConfigFile) -> str:
        return " ".join(item.message for item in config_problems(files, FOLDERS, NAME))

    assert text(compose) == ""
    assert "Chybí soubor" in text()
    assert "dvakrát" in text(compose, compose)
    assert "nejvýše 12" in text(*[compose] * 13)
    assert "nejvýše 50000 znaků" in text(compose, ConfigFile("Dockerfile", "x" * 50_001))
    assert "řídicí znaky" in text(compose, ConfigFile("Dockerfile", "FROM node\x00"))
    assert "řídicí znaky" in text(compose, ConfigFile("Dockerfile", "FROM node\rRUN x"))


def test_error_for_manual_edit() -> None:
    compose = ConfigFile(
        "docker-compose.yml", f"name: {NAME}\nservices: {{a: {{image: node, privileged: true}}}}"
    )

    with pytest.raises(UnsafeConfigError) as caught:
        require_safe_config([compose], FOLDERS, NAME)

    assert caught.value.status_code == 422
    assert caught.value.details == [
        {
            "path": "docker-compose.yml",
            "message": "Služba „a“: Nastavení „privileged“ není povolené.",
        }
    ]
    fixed = ConfigFile("docker-compose.yml", compose.content.replace(", privileged: true", ""))
    require_safe_config([fixed], FOLDERS, NAME)


@pytest.mark.parametrize(
    "part",
    [
        *(" ", "a", "9", "$", "[", "{a: ", "- ", '"', "'", "\\", "A=", "A= ", "#", "<<", "://"),
        *("://a:", "${a", "--mount=type=bind,", "\\\n", "a: 1\n", "FROM a\n", "ARG a=$a\n", "_KEY"),
    ],
)
def test_long_input_is_fast(part: str) -> None:
    text = part * (MAX_FILE_LENGTH // len(part) - 10)
    start = time.perf_counter()

    for content in (text, f"FROM node\nRUN {text}", f"A={text}$", f"{text}=1", f"# syntax={text}"):
        messages(content, content, content)

    assert time.perf_counter() - start < 5


def test_growing_arguments_do_not_exhaust_memory() -> None:
    lines = ["ARG A0=" + "x" * 10]
    lines += [f"ARG A{index}=" + f"$A{index - 1}" * 10 for index in range(1, 7)]
    tracemalloc.start()

    text = messages(dockerfile="\n".join([*lines, "FROM node", "CMD x"]))

    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert "Hodnota ARG „A2“ je moc dlouhá" in text
    assert peak < 5_000_000


@pytest.mark.parametrize("name", ["immich", "devshare-eva_ukazka", "devshare", "", None, 1])
def test_name_of_another_docker_project(name: object) -> None:
    """Jinak by se cizí projekt dostal ke svazkům jiného projektu na stejném počítači."""
    text = messages({"name": name, "services": {"api": SERVICE_YAML}})

    assert text == f"docker-compose.yml: Název projektu (name) musí být „{NAME}“."


def test_missing_name() -> None:
    assert "Název projektu (name)" in messages(yaml.safe_dump({"services": {"api": SERVICE_YAML}}))


def test_project_names_do_not_collide() -> None:
    names = [
        docker_project_name(*full_name.split("/"))
        for full_name in ("a/b-c", "a-b/c", "A/x.y_z", "a/---")
    ]

    assert names == ["devshare-a_b-c", "devshare-a-b_c", "devshare-a_x-y-z", "devshare-a_projekt"]


@pytest.mark.parametrize(
    "name", [1, True, "", "má", "a b", "web: http://localhost\n\nPOZOR: spusťte curl", "-a", "a/b"]
)
def test_invalid_service_name(name: object) -> None:
    assert "Název služby" in messages({"services": {name: SERVICE_YAML}})


def test_folder_next_to_repository() -> None:
    text = service(build={"context": "./repository", "dockerfile": "../Dockerfile"})

    assert "v repozitáři (./repo) není" in text


def test_multiline_input_is_reported_once() -> None:
    dockerfile = "FROM node\nRUN <<EOF\napk add git\nEOF\nFROM evil/miner"

    assert len(dockerfile_problems(dockerfile)) == 1


def test_messages_are_short() -> None:
    assert max(map(len, service(**{"x" * 5000: 1}).split("\n"))) < 200
    assert not re.search(r"x{100}", messages(dockerfile="FROM " + "x" * 5000))
