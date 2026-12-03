"""Falešný GitHub pro end-to-end testy a ukázky bez internetu.

Zapíná se proměnnou GITHUB_FAKE=true (v produkci zakázáno). Místo volání GitHub API
vrací pevně daný ukázkový repozitář – testy tak nezávisí na síti ani na limitu požadavků.

- repozitář, jehož název obsahuje "neexistuje", se tváří jako neexistující (404),
- jakýkoli jiný repozitář vrátí stejný ukázkový obsah se jménem z odkazu,
- má větve "main" a "vyvoj"; commit každé větve má stálé SHA odvozené z názvu.
"""

import hashlib
from datetime import UTC, datetime

from app.modules.projects.github_client import (
    BranchInfo,
    BranchNotFoundError,
    CommitInfo,
    RepoMetadata,
    RepositoryNotFoundError,
    RepoTree,
    TreeEntry,
)
from app.modules.projects.url_parser import RepoRef

FAKE_FILES: dict[str, bytes] = {
    "README.md": "# Ukázkový projekt\n\nSpuštění: `pip install -r requirements.txt`\n".encode(),
    "requirements.txt": b"fastapi\nuvicorn\n",
    "Dockerfile": b'FROM python:3.12-slim\nCMD ["uvicorn", "app.main:app"]\n',
    "app/main.py": b"from fastapi import FastAPI\n\napp = FastAPI()\n",
}


FAKE_BRANCHES = ("main", "vyvoj")


def fake_commit_sha(ref: RepoRef, branch: str) -> str:
    return hashlib.sha1(f"{ref.key}@{branch}".encode()).hexdigest()


class FakeGitHubClient:
    """Stejné rozhraní jako GitHubClient (repozitář, větve, commit, strom, soubory)."""

    def get_repository(self, ref: RepoRef) -> RepoMetadata:
        if "neexistuje" in ref.name.lower():
            raise RepositoryNotFoundError()
        return RepoMetadata(
            owner=ref.owner,
            name=ref.name,
            html_url=ref.url,
            description="Ukázkový repozitář pro testy (falešný GitHub).",
            primary_language="Python",
            license_spdx="MIT",
            stars=42,
            default_branch="main",
            archived=False,
        )

    def get_branches(self, ref: RepoRef) -> list[BranchInfo]:
        return [BranchInfo(name=name, sha=fake_commit_sha(ref, name)) for name in FAKE_BRANCHES]

    def get_commit(self, ref: RepoRef, branch: str) -> CommitInfo | None:
        if branch not in FAKE_BRANCHES:
            raise BranchNotFoundError()
        return CommitInfo(
            sha=fake_commit_sha(ref, branch),
            message=f"Ukázkový commit ve větvi {branch}",
            author="Ukázkový autor",
            date=datetime(2026, 11, 20, 10, 0, tzinfo=UTC),
        )

    def get_tree(self, ref: RepoRef, commit: str) -> RepoTree:
        entries = [TreeEntry(path="app", type="tree", sha="app")]
        entries += [
            TreeEntry(path=path, type="blob", sha=path, size=len(content))
            for path, content in FAKE_FILES.items()
        ]
        return RepoTree(entries=entries)

    def get_blob(self, ref: RepoRef, sha: str) -> bytes:
        return FAKE_FILES[sha]
