"""Testy kontrol ve skriptu start: chybějící programy, nastavení, porty a čekání na aplikaci."""

import re
import shutil
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from socketserver import TCPServer

import pytest

from app.modules.runner.scripts import AppPort
from tests.test_runner_scripts import UP, Computer, command, free_port

# Programy, které skript potřebuje kromě gitu a dockeru.
TOOLS = ("cp", "curl", "dirname", "grep", "printenv", "sed", "tail")
KEYS = ["STRIPE_KEY", "OPENAI_API_KEY"]


@pytest.fixture(params=["sh", "bash", "pwsh"])
def computer(tmp_path: Path, request: pytest.FixtureRequest) -> Computer:
    command(request.param, tmp_path)
    return Computer(tmp_path, request.param)


def prepare(computer: Computer, *ports: AppPort, required: tuple[str, ...] = ()) -> None:
    computer.unpack(computer.commit({"README.md": "x"}), ports=ports, required=required)


def write_env(computer: Computer, content: str) -> None:
    (computer.package / ".env").write_bytes(content.encode("utf-8"))


class Server:
    """Aplikace nebo cizí program na portu počítače."""

    def __init__(self, port: int, status: int = 200) -> None:
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                self.send_response(status)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *_: object) -> None:
                pass

        self.http = TCPServer(("127.0.0.1", port), Handler)
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.http.shutdown()
        self.http.server_close()


@pytest.fixture
def busy_port() -> Iterator[int]:
    port = free_port()
    server = Server(port)
    yield port
    server.close()


# --- programy -----------------------------------------------------------------------------


@pytest.mark.parametrize("missing", ["git", "docker"])
def test_missing_program(computer: Computer, missing: str) -> None:
    prepare(computer)
    for name in {*TOOLS, "git"} - {missing}:
        (computer.programs / name).symlink_to(shutil.which(name) or name)
    if missing == "docker":
        (computer.programs / "docker").unlink()

    result = computer.run(PATH=str(computer.programs))

    computer.assert_refused(result, f"Chybí {missing.capitalize()}. Nainstalujte ho")
    # Dokud něco chybí, nic se nestahuje.
    assert not (computer.package / "repo").exists()


def test_git_placeholder_on_macos(computer: Computer) -> None:
    """Na Macu bez nástrojů Applu příkaz git existuje, ale jen vypíše chybu."""
    prepare(computer)
    computer.add_program("git", '#!/bin/sh\necho "xcode-select: note" >&2\nexit 1\n')

    computer.assert_refused(computer.run(), "Chybí Git.")


@pytest.mark.parametrize(
    ("version", "message"),
    [("", "Chybí Docker Compose."), ("1.29.2", "1.29.2 je příliš starý"), ("v2.23.3", "alespoň")],
)
def test_unsuitable_compose(computer: Computer, version: str, message: str) -> None:
    prepare(computer)

    computer.assert_refused(computer.run(COMPOSE_VERSION=version), message)


@pytest.mark.parametrize("version", ["2.24.0", "v2.24.1-desktop.1", "2.100.0", "5.0.1", "dev"])
def test_suitable_compose(computer: Computer, version: str) -> None:
    prepare(computer)

    assert computer.run(COMPOSE_VERSION=version).returncode == 0


def test_docker_is_not_running(computer: Computer) -> None:
    prepare(computer)

    result = computer.run(DOCKER_ERROR="failed to connect to the docker API")

    computer.assert_refused(result, "Docker neběží. Spusťte ho")


def test_docker_without_permission(tmp_path: Path) -> None:
    """Častá chyba na Linuxu, na Windows nenastává."""
    computer = Computer(tmp_path, "sh")
    prepare(computer)

    result = computer.run(DOCKER_ERROR="permission denied while trying to connect")

    computer.assert_refused(result, "K Dockeru nemáte oprávnění")


# --- proměnné, které musí doplnit uživatel ------------------------------------------------


def test_missing_values_stop_only_first_start(computer: Computer) -> None:
    prepare(computer, required=tuple(KEYS))

    first = computer.run()

    computer.assert_refused(first, "V souboru .env doplňte hodnoty: STRIPE_KEY OPENAI_API_KEY")
    assert (computer.package / ".env").exists()

    # Podruhé uživatel rozhodl, že hodnoty nepotřebuje.
    second = computer.run()

    assert second.returncode == 0, second.stderr
    assert "nejsou vyplněné hodnoty: STRIPE_KEY OPENAI_API_KEY" in second.stdout
    assert computer.docker_calls == [UP]


@pytest.mark.parametrize(
    ("env", "missing"),
    [
        ("STRIPE_KEY=sk\nOPENAI_API_KEY='k'\n", ""),
        ('STRIPE_KEY = "sk"\r\nOPENAI_API_KEY=x\r\n', ""),
        ("STRIPE_KEY=\r\nOPENAI_API_KEY=x\r\n", "STRIPE_KEY"),
        ("STRIPE_KEY=\"\"\nOPENAI_API_KEY=''\n", "STRIPE_KEY OPENAI_API_KEY"),
        ("STRIPE_KEY= # doplnit\nOPENAI_API_KEY=x\n", "STRIPE_KEY"),
        ("#STRIPE_KEY=sk\nMOJE_STRIPE_KEY=sk\nOPENAI_API_KEY=x\n", "STRIPE_KEY"),
        ("", "STRIPE_KEY OPENAI_API_KEY"),
    ],
)
def test_filled_values(computer: Computer, env: str, missing: str) -> None:
    prepare(computer, required=tuple(KEYS))
    write_env(computer, env)

    result = computer.run()

    assert result.returncode == 0, result.stderr
    warning = re.search(r"nejsou vyplněné hodnoty: (.+)", result.stdout)
    assert (warning.group(1).strip() if warning else "") == missing


# --- porty --------------------------------------------------------------------------------


def test_busy_port(computer: Computer, busy_port: int) -> None:
    prepare(computer, AppPort("api", busy_port, "HOST_PORT_API"))

    result = computer.run()

    computer.assert_refused(result, f"Port {busy_port} používá jiný program")
    assert "HOST_PORT_API=8123" in result.stdout + result.stderr
    assert not (computer.package / "repo").exists()


def test_busy_port_without_variable(computer: Computer, busy_port: int) -> None:
    prepare(computer, AppPort("web", free_port(), None), AppPort("api", busy_port, None))

    result = computer.run()

    computer.assert_refused(result, f"Port {busy_port} používá jiný program. Ukončete ho a")


@pytest.mark.parametrize("source", ["soubor", "uvozovky", "terminál"])
def test_changed_port_is_used(computer: Computer, busy_port: int, source: str) -> None:
    prepare(computer, AppPort("api", busy_port, "HOST_PORT_API"))
    port = free_port()
    env = {"soubor": f"X=1\r\nHOST_PORT_API={port}\r\n", "uvozovky": f'HOST_PORT_API = "{port}"\n'}
    # Proměnná z terminálu má u Dockeru přednost před souborem.
    write_env(computer, env.get(source, f"HOST_PORT_API={busy_port}\n"))

    result = computer.run(**({"HOST_PORT_API": str(port)} if source == "terminál" else {}))

    assert result.returncode == 0, result.stderr
    assert f"api: http://localhost:{port}" in result.stdout


def test_running_project_does_not_block_itself(computer: Computer, busy_port: int) -> None:
    prepare(computer, AppPort("api", busy_port, "HOST_PORT_API"))

    result = computer.run(RUNNING="3f2a9c1")

    assert result.returncode == 0, result.stderr
    assert "Projekt běží." in result.stdout


# --- po spuštění --------------------------------------------------------------------------


@pytest.mark.parametrize("status", [200, 302, 404])
def test_waits_for_answer(computer: Computer, status: int) -> None:
    """Aplikace naběhne až po prvním neúspěšném pokusu. Stačí odpověď, která není chybou serveru."""
    port = free_port()
    prepare(computer, AppPort("api", port, None), AppPort("web", port, None))
    servers: list[Server] = []

    ready = computer.root / "aplikace-bezi"

    def start_after_first_attempt() -> None:
        deadline = time.monotonic() + 30
        while computer.attempts < 2 and time.monotonic() < deadline:
            time.sleep(0.01)
        servers.append(Server(port, status))
        ready.touch()

    thread = threading.Thread(target=start_after_first_attempt)
    thread.start()
    result = computer.run(WAIT_FOR=str(ready))
    thread.join()
    servers[0].close()

    assert result.returncode == 0, result.stderr
    assert computer.attempts == 2
    assert "Projekt běží." in result.stdout
    assert f"  api: http://localhost:{port}\n  web: http://localhost:{port}\n" in result.stdout


def test_application_answers_with_error(computer: Computer) -> None:
    port, other = free_port(), free_port()
    prepare(computer, AppPort("api", port, None), AppPort("web", other, None))
    servers: list[Server] = []
    ready = computer.root / "aplikace-bezi"

    def start_after_first_attempt() -> None:
        deadline = time.monotonic() + 30
        while computer.attempts < 2 and time.monotonic() < deadline:
            time.sleep(0.01)
        servers.extend([Server(port, 500), Server(other)])
        ready.touch()

    thread = threading.Thread(target=start_after_first_attempt)
    thread.start()
    result = computer.run(WAIT_FOR=str(ready))
    thread.join()
    for server in servers:
        server.close()

    assert result.returncode == 0, result.stderr
    assert computer.attempts == 10
    assert "odpovídá chybou (HTTP 500)" in result.stdout
    assert "chyba z aplikace" in result.stdout
    assert "Projekt běží" not in result.stdout
    assert f"http://localhost:{port}" in result.stdout


def test_application_does_not_answer(computer: Computer) -> None:
    port = free_port()
    prepare(computer, AppPort("api", port, None))

    result = computer.run()

    assert result.returncode == 0, result.stderr
    assert computer.attempts == 30
    assert "zatím neodpovídá" in result.stdout
    assert "Projekt běží" not in result.stdout
    assert f"http://localhost:{port}" in result.stdout


def test_application_crashed(computer: Computer) -> None:
    prepare(computer, AppPort("api", free_port(), None))

    result = computer.run(EXITED="migrace 0\napi 1")

    output = result.stdout + result.stderr
    assert result.returncode == 1
    assert "hned skončil" in output
    assert "chyba z aplikace" in output
    assert "http://localhost" not in output


def test_finished_helper_is_not_crash(computer: Computer) -> None:
    prepare(computer)

    result = computer.run(EXITED="migrace 0")

    assert result.returncode == 0, result.stderr
    assert "Projekt běží." in result.stdout


def test_works_without_curl(tmp_path: Path) -> None:
    """Na některých Linuxech curl chybí. Porty se pak nekontrolují, projekt se ale spustí."""
    computer = Computer(tmp_path, "sh")
    prepare(computer, AppPort("api", free_port(), None))
    for name in {*TOOLS, "git"} - {"curl"}:
        (computer.programs / name).symlink_to(shutil.which(name) or name)

    result = computer.run(PATH=str(computer.programs))

    assert result.returncode == 0, result.stderr
    assert computer.docker_calls == [UP]
    # Bez programu curl nemá čekání smysl.
    assert computer.attempts == 1
    assert "api: http://localhost" in result.stdout
