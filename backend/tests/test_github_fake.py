"""Testy falešného GitHubu pro end-to-end testy (GITHUB_FAKE=true)."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.modules.projects.github_client import (
    BranchNotFoundError,
    GitHubClient,
    RepositoryNotFoundError,
    get_github_client,
)
from app.modules.projects.github_fake import FAKE_FILES, FakeGitHubClient
from app.modules.projects.repo_reader import read_repository
from app.modules.projects.url_parser import RepoRef

REF = RepoRef(owner="e2e-test", name="ukazkovy-projekt")


def test_dependency_returns_real_client_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "github_fake", False)

    client = next(get_github_client())

    assert isinstance(client, GitHubClient)


def test_dependency_returns_fake_client_when_enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "github_fake", True)

    client = next(get_github_client())

    assert isinstance(client, FakeGitHubClient)


def test_fake_repository_uses_name_from_link() -> None:
    metadata = FakeGitHubClient().get_repository(REF)

    assert metadata.ref == REF
    assert metadata.license_spdx == "MIT"
    assert metadata.default_branch == "main"


def test_fake_repository_can_be_missing() -> None:
    with pytest.raises(RepositoryNotFoundError):
        FakeGitHubClient().get_repository(RepoRef(owner="nikdo", name="neexistuje"))


def test_fake_repository_works_with_repo_reader() -> None:
    client = FakeGitHubClient()

    snapshot = read_repository(client, client.get_repository(REF))  # type: ignore[arg-type]

    assert {item["path"] for item in snapshot.file_tree} == {"app", *FAKE_FILES}
    assert [item["path"] for item in snapshot.key_files] == [
        "README.md",
        "requirements.txt",
        "Dockerfile",
        "app/main.py",
    ]
    assert snapshot.key_files[0]["content"].startswith("# Ukázkový projekt")


@pytest.mark.parametrize(
    ("name", "language", "file"),
    [
        ("react-portfolio", "JavaScript", "src/main.jsx"),
        ("node-chat", "JavaScript", "server.js"),
        ("fastapi-todo", "Python", "app/main.py"),
    ],
)
def test_fake_project_depends_on_name(name: str, language: str, file: str) -> None:
    client = FakeGitHubClient()
    ref = RepoRef(owner="demo", name=name)

    snapshot = read_repository(client, client.get_repository(ref))  # type: ignore[arg-type]

    assert client.get_repository(ref).primary_language == language
    assert file in {item["path"] for item in snapshot.file_tree}
    assert snapshot.key_files


def test_fake_github_is_forbidden_in_production() -> None:
    with pytest.raises(ValidationError, match="GITHUB_FAKE"):
        Settings(
            _env_file=None,
            environment="production",
            jwt_secret_key="x" * 48,
            refresh_cookie_secure=True,
            github_fake=True,
        )


def test_fake_branches_have_stable_commits() -> None:
    client = FakeGitHubClient()

    branches = client.get_branches(REF)
    commit = client.get_commit(REF, "main")

    assert [branch.name for branch in branches] == ["main", "vyvoj"]
    assert commit is not None
    assert commit.sha == branches[0].sha
    assert len(commit.sha) == 40
    # Stejný repozitář a větev → vždy stejné SHA (aktualizace nic nezmění).
    assert client.get_commit(REF, "main") == commit
    assert client.get_commit(REF, "vyvoj").sha != commit.sha


def test_fake_unknown_branch() -> None:
    with pytest.raises(BranchNotFoundError):
        FakeGitHubClient().get_commit(REF, "neexistuje")
