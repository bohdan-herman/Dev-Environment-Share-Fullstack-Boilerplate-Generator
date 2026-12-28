"""Skutečné spuštění tří ukázkových projektů v Dockeru.

Test projde stejnou cestou jako uživatel: rozbalí balíček, spustí start, otevře vypsanou adresu
a projekt zase ukončí. Jen repozitář se místo z GitHubu stahuje ze složky sample_projects.

Do běžné sady nepatří, potřebuje běžící Docker a internet: pytest -m docker
"""

import io
import os
import re
import secrets
import shutil
import subprocess
import zipfile
from collections.abc import Callable, Iterator
from contextlib import ExitStack
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest

from app.modules.ai.fake import FAKE_RESULTS
from app.modules.ai.result import AnalysisResult
from app.modules.ai.security import require_safe_config
from app.modules.ai.templates import ConfigSource, build_config
from app.modules.project_config.models import ProjectConfig
from app.modules.projects.models import Project
from app.modules.runner.package import build_package, package_name
from tests.test_runner_scripts import command, free_port, git

pytestmark = pytest.mark.docker

SAMPLES = Path(__file__).parent / "sample_projects"
OWNER = "devshare-test"
SHELLS = [
    "sh",
    pytest.param(
        "pwsh",
        marks=pytest.mark.skipif(
            shutil.which("pwsh") is None and not os.environ.get("CI"),
            reason="pwsh není nainstalovaný",
        ),
    ),
]
# Co by odpověděla AI. Ukázka v Pythonu navíc ukládá do databáze.
RESULTS: dict[str, dict[str, Any]] = {
    "nodejs": FAKE_RESULTS["nodejs"],
    "python": FAKE_RESULTS["python"]
    | {
        "databases": ["postgresql"],
        "environment": [
            {
                "name": "DATABASE_URL",
                "example": "postgresql://app:app@postgresql:5432/app",
                "description": "Adresa databáze.",
                "is_secret": False,
            }
        ],
    },
    "react": FAKE_RESULTS["react"],
}


def docker(*args: str, folder: Path | None = None) -> str:
    result = subprocess.run(
        ["docker", *args], cwd=folder, capture_output=True, text=True, timeout=120
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


class RunningProject:
    """Ukázkový projekt rozbalený z balíčku. Každý má vlastní název, kolize tak nehrozí."""

    def __init__(self, root: Path, kind: str, shell: str) -> None:
        self.shell = shell
        repo_name = f"{kind}-{secrets.token_hex(4)}"
        repo = root / "github" / OWNER / repo_name
        shutil.copytree(
            SAMPLES / kind, repo, ignore=shutil.ignore_patterns("node_modules", "__pycache__")
        )
        git(repo, "init", "--quiet")
        git(repo, "add", "--all")
        git(repo, "commit", "--quiet", "-m", "Ukázka")

        project = Project(repo_owner=OWNER, repo_name=repo_name, key_files=[])
        source = ConfigSource.from_project(project)
        self.name = source.project_name
        result = AnalysisResult.model_validate(RESULTS[kind])
        files = build_config(result, source)
        require_safe_config(files, {""}, source.project_name)
        config = ProjectConfig(
            commit_sha=git(repo, "rev-parse", "HEAD"),
            files=[{"path": item.path, "content": item.content} for item in files],
            updated_at=datetime.now(UTC),
        )
        with zipfile.ZipFile(io.BytesIO(build_package(project, config))) as archive:
            archive.extractall(root)
        self.folder = root / package_name(project)

        git_config = root / "gitconfig"
        git_config.write_text(
            f'[url "{(root / "github").as_uri()}/"]\n\tinsteadOf = https://github.com/\n'
        )
        self.port = free_port()
        self.env = {name: value for name, value in os.environ.items() if "GIT_" not in name} | {
            "GIT_CONFIG_GLOBAL": str(git_config),
            "GIT_CONFIG_NOSYSTEM": "1",
            f"HOST_PORT_{result.services[0].name.upper()}": str(self.port),
        }

    def _run(self, script: str) -> str:
        result = subprocess.run(
            command(self.shell, self.folder / script),
            env=self.env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            # Poprvé se stahují image a závislosti.
            timeout=600,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        return result.stdout

    def start(self) -> str:
        """Spustí projekt a vrátí adresu, kterou skript vypsal."""
        output = self._run("start")
        assert "Projekt běží." in output
        addresses = re.findall(r"http://localhost:\d+", output)
        assert addresses == [f"http://localhost:{self.port}"]
        return addresses[0]

    def stop(self) -> None:
        self._run("stop")

    def left_behind(self, *kinds: str) -> dict[str, str]:
        """Co z projektu v Dockeru zůstalo."""
        label = f"label=com.docker.compose.project={self.name}"
        commands = {
            "container": ("ps", "--all"),
            "network": ("network", "ls"),
            "volume": ("volume", "ls"),
            "image": ("images",),
        }
        found = {
            kind: docker(*commands[kind], "--quiet", "--filter", label)
            for kind in kinds or commands
        }
        return {kind: ids for kind, ids in found.items() if ids}

    def remove(self) -> None:
        """Smaže všechno, co test v Dockeru vytvořil, i když v půlce spadl."""
        docker(
            *("compose", "-f", "docker-compose.yml", "down"),
            *("--volumes", "--remove-orphans", "--rmi", "local"),
            folder=self.folder,
        )
        assert self.left_behind() == {}


@pytest.fixture
def run(tmp_path: Path) -> Iterator[Callable[[str, str], RunningProject]]:
    with ExitStack() as cleanup:

        def prepare(kind: str, shell: str) -> RunningProject:
            project = RunningProject(tmp_path, kind, shell)
            cleanup.callback(project.remove)
            return project

        yield prepare


Run = Callable[[str, str], RunningProject]


@pytest.mark.parametrize("shell", SHELLS)
def test_nodejs_project(run: Run, shell: str) -> None:
    project = run("nodejs", shell)

    assert httpx.get(project.start()).json() == {"message": "Ahoj z Node.js"}

    project.stop()
    assert project.left_behind("container", "network") == {}


@pytest.mark.parametrize("shell", SHELLS)
def test_python_project_keeps_data(run: Run, shell: str) -> None:
    project = run("python", shell)

    # Skript sám otevírá stránku, dokud neodpoví, proto se počítá od první odpovědi tady.
    first = httpx.get(project.start()).json()
    assert first["message"] == "Ahoj z Pythonu"

    project.stop()
    # Podle hlášky po ukončení data zůstanou a po novém spuštění tam mají být.
    assert project.left_behind("container", "network") == {}
    assert project.left_behind("volume")
    assert httpx.get(project.start()).json()["visits"] > first["visits"]


@pytest.mark.parametrize("shell", SHELLS)
def test_react_project(run: Run, shell: str) -> None:
    project = run("react", shell)

    address = project.start()
    assert '<div id="root"></div>' in httpx.get(address).text
    # Zdrojový soubor přeložený pro prohlížeč, tedy opravdu běží Vite.
    script = httpx.get(f"{address}/src/main.jsx")
    assert "javascript" in script.headers["content-type"]
    assert "Ahoj z Reactu" in script.text
    assert "<h1>" not in script.text

    project.stop()
    assert project.left_behind("container", "network") == {}
