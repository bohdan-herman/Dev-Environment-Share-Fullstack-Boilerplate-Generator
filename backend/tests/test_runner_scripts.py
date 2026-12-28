"""Testy spouštěcích skriptů: podoba, vložení příkazů a skutečné spuštění s falešným Dockerem.

Skripty tu stahují skutečným Gitem z repozitáře na disku (nastavení `insteadOf` přesměruje
github.com do dočasné složky). Příkaz `docker` je podvržený a jen zapíše, s čím se spustil.
Kontroly před spuštěním a čekání na aplikaci testuje test_runner_environment.py.
"""

import atexit
import os
import shutil
import socket
import subprocess
import tempfile
import threading
from collections.abc import Iterable, Iterator
from functools import cache
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from socketserver import TCPServer

import pytest

from app.modules.ai.fake import FAKE_RESULTS
from app.modules.ai.result import AnalysisResult
from app.modules.ai.security import build_folders
from app.modules.ai.templates import ConfigSource, OwnDockerfile, build_config
from app.modules.projects.url_parser import RepoRef
from app.modules.runner.scripts import AppPort, build_scripts, quote_powershell

SNAPSHOTS = Path(__file__).parent / "snapshots"
REPO = RepoRef("jan", "ukazka")
UP = "compose -f docker-compose.yml up --build --detach --remove-orphans"
DOWN = "compose -f docker-compose.yml down --remove-orphans"

# Zapisuje jen up a down. Co hlásí ostatní příkazy, určují testy proměnnými prostředí.
FAKE_DOCKER = """#!/bin/sh
case "$*" in
  "compose version"*) echo "${COMPOSE_VERSION-5.6.0}"; [ -n "${COMPOSE_VERSION-5.6.0}" ]; exit ;;
  info) echo "${DOCKER_ERROR-}" >&2; [ -z "${DOCKER_ERROR-}" ]; exit ;;
  *" ps --quiet") echo "${RUNNING-}"; exit ;;
  *" ps --all "*)
    echo pokus >> "$DOCKER_LOG.pokusy"
    # Druhý pokus počká, až test spustí aplikaci.
    if [ -n "${WAIT_FOR-}" ] && [ "$(grep -c . "$DOCKER_LOG.pokusy")" -ge 2 ]; then
      while [ ! -e "$WAIT_FOR" ]; do /bin/sleep 0.01; done
    fi
    echo "${EXITED-}"; exit ;;
  *" logs "*) echo "chyba z aplikace"; exit ;;
esac
echo "$(pwd -P)|$*" >> "$DOCKER_LOG"
exit "${DOCKER_EXIT:-0}"
"""

# Po vykonání kteréhokoli z nich by vznikl soubor "vlozeno".
HOSTILE_NAMES = [
    "$(touch vlozeno)",
    "`touch vlozeno`",
    "'; touch vlozeno; '",
    '"; touch vlozeno; "',
    "a & touch vlozeno",
    "a\ntouch vlozeno\n",
    "\u2019; touch vlozeno; \u2019",
    "$(New-Item vlozeno)",
    "'); touch vlozeno; ('",
    "@@COMMIT@@",
    "-rf *",
    "složka s mezerou [1]",
]


def command(shell: str, script: Path) -> list[str]:
    """Spuštění skriptu v daném shellu. PowerShell je v CI vždy, na počítači být nemusí."""
    if shutil.which(shell) is None and not os.environ.get("CI"):
        pytest.skip(f"{shell} není nainstalovaný")
    program = shutil.which(shell) or shell
    if shell == "pwsh":
        return [program, "-NoProfile", "-NonInteractive", "-File", f"{script}.ps1"]
    return [program, f"{script}.sh"]


@cache
def shared_program(content: str) -> Path:
    """Podvržený program společný pro všechny testy. Každý nový macOS při spuštění prověřuje."""
    folder = tempfile.mkdtemp(prefix="devshare-test-")
    atexit.register(shutil.rmtree, folder, ignore_errors=True)
    program = Path(folder) / "program"
    program.write_text(content)
    program.chmod(0o755)
    return program


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def git(folder: Path, *args: str) -> str:
    identity = ["-c", "user.name=Test", "-c", "user.email=test@example.cz"]
    result = subprocess.run(
        ["git", *identity, "-C", str(folder), *args], capture_output=True, text=True, check=True
    )
    return result.stdout.strip()


class Computer:
    """Počítač uživatele: rozbalený balíček, falešný Docker a repozitáře místo GitHubu."""

    def __init__(self, root: Path, shell: str) -> None:
        self.shell = shell
        self.root = root
        self.github = root / "github"
        self.package = root / "balíček s mezerou"
        self.package.mkdir()
        self.docker_log = root / "docker.log"
        self.git_config = root / "gitconfig"
        self.redirect_github(self.github.as_uri())

        programs = root / "bin"
        programs.mkdir()
        self.programs = programs
        self.add_program("docker", FAKE_DOCKER)
        self.add_program("sleep", "#!/bin/sh\n")
        self.env = {name: value for name, value in os.environ.items() if "GIT_" not in name} | {
            "PATH": f"{programs}{os.pathsep}{os.environ['PATH']}",
            "HOME": str(root),
            "DOCKER_LOG": str(self.docker_log),
            "GIT_CONFIG_GLOBAL": str(self.git_config),
            "GIT_CONFIG_NOSYSTEM": "1",
        }

    def add_program(self, name: str, content: str) -> None:
        (self.programs / name).symlink_to(shared_program(content))

    def redirect_github(self, target: str, extra: str = "") -> None:
        # Git pro Windows má autocrlf běžně zapnuté.
        self.git_config.write_text(
            f'[url "{target}/"]\n\tinsteadOf = https://github.com/\n'
            f"[core]\n\tautocrlf = true\n{extra}",
            encoding="utf-8",
        )

    def commit(self, files: dict[str, str], repo: RepoRef = REPO) -> str:
        folder = self.github / repo.owner / repo.name
        if not folder.exists():
            folder.mkdir(parents=True)
            git(folder, "init", "--quiet")
        for path, content in files.items():
            (folder / path).parent.mkdir(parents=True, exist_ok=True)
            (folder / path).write_text(content, encoding="utf-8")
        git(folder, "add", "--all")
        git(folder, "commit", "--quiet", "--allow-empty", "-m", "Test")
        return git(folder, "rev-parse", "HEAD")

    def unpack(
        self,
        commit: str,
        folders: list[str] | None = None,
        repo: RepoRef = REPO,
        ports: Iterable[AppPort] = (),
        required: Iterable[str] = (),
    ) -> None:
        for item in build_scripts(repo, commit, folders or ["."], ports, required):
            # V PowerShellu je čekání vestavěné, podvrhnout ho jako program sleep nejde.
            content = item.content.replace("Start-Sleep -Seconds 2", "Start-Sleep -Milliseconds 5")
            (self.package / item.path).write_bytes(content.encode("utf-8"))
        (self.package / ".env.example").write_text("KLIC=ukazka\n")

    def run(self, script: str = "start", **env: str) -> subprocess.CompletedProcess[str]:
        # Spouští se odjinud, skript si svou složku musí najít sám.
        return subprocess.run(
            command(self.shell, self.package / script),
            cwd=self.root,
            env=self.env | env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=60,
        )

    @property
    def docker_calls(self) -> list[str]:
        if not self.docker_log.exists():
            return []
        lines = self.docker_log.read_text(encoding="utf-8").splitlines()
        assert all(line.startswith(f"{self.package.resolve()}|") for line in lines)
        return [line.rpartition("|")[2] for line in lines]

    @property
    def attempts(self) -> int:
        """Kolikrát skript po spuštění zkoušel, jestli aplikace odpovídá."""
        log = Path(f"{self.docker_log}.pokusy")
        return len(log.read_text().splitlines()) if log.exists() else 0

    def assert_refused(self, result: subprocess.CompletedProcess[str], message: str) -> None:
        assert result.returncode == 1, result.stderr
        assert message in " ".join((result.stdout + result.stderr).split())
        assert self.docker_calls == []


@pytest.fixture(params=["sh", "bash", "pwsh"])
def computer(tmp_path: Path, request: pytest.FixtureRequest) -> Computer:
    command(request.param, tmp_path)
    return Computer(tmp_path, request.param)


# --- podoba skriptů -----------------------------------------------------------------------


@pytest.mark.parametrize("name", ["start.sh", "stop.sh", "start.ps1", "stop.ps1"])
def test_snapshot(name: str) -> None:
    """Po záměrné změně skriptů: smazat otisk a spustit s UPDATE_SNAPSHOTS=1."""
    scripts = {
        item.path: item.content
        for item in build_scripts(
            REPO,
            "a" * 40,
            [".", "packages/web"],
            [AppPort("api", 8000, "HOST_PORT_API"), AppPort("web", 3000, None)],
            ["STRIPE_KEY", "OPENAI_API_KEY"],
        )
    }
    current = scripts[name].removeprefix("\ufeff").replace("\r\n", "\n")
    snapshot = SNAPSHOTS / f"runner_{name}"
    if os.environ.get("UPDATE_SNAPSHOTS") and not snapshot.exists():
        snapshot.write_text(current, encoding="utf-8")

    assert current == snapshot.read_text(encoding="utf-8")


def test_encoding_suits_each_system() -> None:
    for item in build_scripts(REPO, "a" * 40, ["."]):
        is_windows = item.path.endswith(".ps1")
        assert item.content.startswith("\ufeff") is is_windows
        assert item.content.count("\r\n") == (item.content.count("\n") if is_windows else 0)
        assert "@@" not in item.content


@pytest.mark.parametrize("shell", ["sh", "bash", "dash"])
def test_shell_syntax(shell: str, tmp_path: Path) -> None:
    command(shell, tmp_path)
    for item in build_scripts(REPO, "a" * 40, HOSTILE_NAMES):
        if item.path.endswith(".sh"):
            subprocess.run([shell, "-n"], input=item.content, text=True, check=True)


# --- vložení příkazů ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "commit",
    ["", "main", "--upload-pack=touch vlozeno", "$(touch vlozeno)", "a" * 39, "a" * 40 + "\n"],
)
def test_only_full_commit_is_accepted(commit: str) -> None:
    with pytest.raises(ValueError, match="commit"):
        build_scripts(REPO, commit, ["."])


def test_powershell_quoting() -> None:
    assert quote_powershell("a$b`c") == "'a$b`c'"
    # Typografické uvozovky v PowerShellu ukončují text stejně jako obyčejné.
    assert quote_powershell("'\u2018\u2019\u201a\u201b") == (
        "'''\u2018\u2018\u2019\u2019\u201a\u201a\u201b\u201b'"
    )


def test_folder_name_is_never_executed(computer: Computer) -> None:
    commit = computer.commit({f"{name}/soubor": "x" for name in HOSTILE_NAMES})
    computer.unpack(commit, HOSTILE_NAMES)

    result = computer.run()

    # Všechny složky se našly pod svým přesným jménem.
    assert result.returncode == 0, result.stderr
    assert computer.docker_calls == [UP]
    assert list(computer.root.rglob("vlozeno")) == []


@pytest.mark.parametrize(
    "name", ["$(touch vlozeno)", "'; touch vlozeno; '", "\u2019; touch vlozeno; \u2019"]
)
def test_repository_name_is_never_executed(computer: Computer, name: str) -> None:
    repo = RepoRef("jan", name)
    computer.unpack(computer.commit({"a": "x"}, repo), repo=repo)

    result = computer.run()

    assert result.returncode == 0, result.stderr
    assert (computer.package / "repo/a").exists()
    assert list(computer.root.rglob("vlozeno")) == []


# --- spuštění -----------------------------------------------------------------------------


def test_line_ends_stay_as_in_repository(computer: Computer) -> None:
    """Git pro Windows ukládá textové soubory s CRLF a skript by v kontejneru nešel spustit."""
    files = {".gitattributes": "* text=auto\n", "entrypoint.sh": "#!/bin/sh\necho ok\n"}
    computer.redirect_github(computer.github.as_uri(), extra="\teol = crlf\n")
    computer.unpack(computer.commit(files))

    result = computer.run()

    assert result.returncode == 0, result.stderr
    assert (computer.package / "repo/entrypoint.sh").read_bytes() == b"#!/bin/sh\necho ok\n"


@pytest.mark.parametrize(("path", "folders"), [("", {"."}), ("web", {"."}), ("own", {".", "own"})])
def test_start_accepts_generated_config(computer: Computer, path: str, folders: set[str]) -> None:
    """Složky z konfigurace, kterou složil server, skript v repozitáři opravdu najde."""
    [service] = FAKE_RESULTS["python"]["services"]
    result = FAKE_RESULTS["python"] | {"services": [service | {"path": path}]}
    dockerfile = OwnDockerfile("own/Dockerfile", "FROM nginx\n", "own", 80, True)
    source = ConfigSource("ukazka", {"own": dockerfile})
    files = build_config(AnalysisResult.model_validate(result), source)
    found = build_folders([{"path": item.path, "content": item.content} for item in files])
    assert found == folders
    computer.unpack(computer.commit({"web/a": "x", "own/a": "x"}), list(found))

    started = computer.run()

    assert started.returncode == 0, started.stderr
    assert computer.docker_calls == [UP]


def test_start_downloads_exact_commit(computer: Computer) -> None:
    commit = computer.commit({"verze": "stará\n", "web/index.js": "x"})
    computer.commit({"verze": "nová\n"})
    computer.unpack(commit, ["web"])

    result = computer.run()

    assert result.returncode == 0, result.stderr
    # Bajty beze změny, tedy i bez převodu konců řádků.
    assert (computer.package / "repo/verze").read_bytes() == "stará\n".encode()
    assert (computer.package / ".env").read_text() == "KLIC=ukazka\n"
    assert computer.docker_calls == [UP]
    assert "Projekt běží" in result.stdout


def test_second_start_changes_nothing(computer: Computer) -> None:
    computer.unpack(computer.commit({"verze": "1"}))
    computer.run()
    (computer.package / ".env").write_text("KLIC=muj\n")
    (computer.package / "repo/verze").write_text("moje úprava", encoding="utf-8")
    # Už stažený projekt jde spustit i bez internetu.
    shutil.rmtree(computer.github)

    result = computer.run()

    assert result.returncode == 0, result.stderr
    assert (computer.package / ".env").read_text() == "KLIC=muj\n"
    assert (computer.package / "repo/verze").read_text(encoding="utf-8") == "moje úprava"
    assert computer.docker_calls == [UP, UP]


def test_newer_package_updates_repository(computer: Computer) -> None:
    computer.unpack(computer.commit({"verze": "1"}))
    computer.run()
    computer.unpack(computer.commit({"verze": "2"}))

    assert computer.run().returncode == 0
    assert (computer.package / "repo/verze").read_text() == "2"


def test_update_does_not_overwrite_changes(computer: Computer) -> None:
    computer.unpack(computer.commit({"verze": "1"}))
    computer.run()
    computer.docker_log.unlink()
    (computer.package / "repo/verze").write_text("moje")
    computer.unpack(computer.commit({"verze": "2"}))

    computer.assert_refused(computer.run(), "Ve složce repo jsou změny")
    assert (computer.package / "repo/verze").read_text() == "moje"


def test_interrupted_download_is_finished(computer: Computer) -> None:
    computer.unpack(computer.commit({"verze": "1"}))
    repo = computer.package / "repo"
    repo.mkdir()
    git(repo, "init", "--quiet")
    (repo / "verze").write_text("půlka", encoding="utf-8")

    assert computer.run().returncode == 0
    assert (repo / "verze").read_text() == "1"


def test_foreign_repo_folder_is_untouched(computer: Computer) -> None:
    computer.unpack(computer.commit({"verze": "1"}))
    # Balíček rozbalený uvnitř jiného repozitáře: Git by jinak pracoval s ním.
    git(computer.package, "init", "--quiet")
    (computer.package / "repo").mkdir()
    (computer.package / "repo/verze").write_text("moje")

    computer.assert_refused(computer.run(), "Složka repo už existuje")
    assert [item.name for item in (computer.package / "repo").iterdir()] == ["verze"]


def test_git_variables_do_not_redirect_download(computer: Computer) -> None:
    other = computer.root / "jiny"
    other.mkdir()
    git(other, "init", "--quiet")
    (other / "prace").write_text("moje")
    computer.unpack(computer.commit({"verze": "1"}))

    result = computer.run(GIT_DIR=str(other / ".git"), GIT_WORK_TREE=str(other))

    assert result.returncode == 0, result.stderr
    assert (computer.package / "repo/verze").exists()
    assert sorted(item.name for item in other.iterdir()) == [".git", "prace"]


def test_missing_commit(computer: Computer) -> None:
    computer.commit({"verze": "1"})
    computer.unpack("b" * 40)

    computer.assert_refused(computer.run(), "Projekt se nepodařilo stáhnout")


@pytest.fixture
def login_server() -> Iterator[str]:
    """Server, který jako GitHub u neexistujícího repozitáře chce přihlášení."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="GitHub"')
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *_: object) -> None:
            pass

    with TCPServer(("127.0.0.1", 0), Handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        yield f"http://127.0.0.1:{server.server_address[1]}"
        server.shutdown()


def test_credentials_are_not_used(computer: Computer, login_server: str) -> None:
    spy = computer.root / "prihlaseni"
    spy.write_text(f'#!/bin/sh\ntouch "{computer.root}/ptal-se"\necho heslo\n')
    spy.chmod(0o755)
    helper = f"\taskPass = {spy}\n[credential]\n\thelper = {spy}\n"
    computer.redirect_github(login_server, helper)
    computer.unpack("a" * 40)

    result = computer.run(GIT_ASKPASS=str(spy), SSH_ASKPASS=str(spy))

    computer.assert_refused(result, "Projekt se nepodařilo stáhnout")
    assert not (computer.root / "ptal-se").exists()


@pytest.mark.parametrize("link", ["web", "packages"])
def test_linked_folder_is_refused(computer: Computer, link: str) -> None:
    secret = computer.root / "soukrome"
    (secret / "web").mkdir(parents=True)
    computer.commit({"README.md": "x"})
    (computer.github / "jan/ukazka" / link).symlink_to(secret)
    computer.unpack(computer.commit({}), ["web" if link == "web" else "packages/web"])

    computer.assert_refused(computer.run(), "je to odkaz jinam")


def test_missing_folder_is_refused(computer: Computer) -> None:
    computer.unpack(computer.commit({"README.md": "x"}), ["web"])

    computer.assert_refused(computer.run(), "v repozitáři chybí")


@pytest.mark.parametrize(
    ("script", "call", "message"),
    [("start", UP, "nepodařilo spustit"), ("stop", DOWN, "nepodařilo ukončit")],
)
def test_docker_failure(computer: Computer, script: str, call: str, message: str) -> None:
    computer.unpack(computer.commit({"verze": "1"}))

    result = computer.run(script, DOCKER_EXIT="17")

    assert result.returncode == 1
    assert message in result.stdout + result.stderr
    assert "běží" not in result.stdout
    assert computer.docker_calls == [call]


def test_stop(computer: Computer) -> None:
    computer.unpack("a" * 40)

    result = computer.run("stop")

    assert result.returncode == 0, result.stderr
    assert "Projekt je ukončený" in result.stdout
    assert computer.docker_calls == [DOWN]
