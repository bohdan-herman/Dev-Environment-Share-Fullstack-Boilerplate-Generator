"""Falešný GitHub pro end-to-end testy a ukázky bez internetu.

Zapíná se proměnnou GITHUB_FAKE=true (v produkci zakázáno). Místo volání GitHub API
vrací pevně daný ukázkový repozitář – testy tak nezávisí na síti ani na limitu požadavků.

- repozitář, jehož název obsahuje "neexistuje", se tváří jako neexistující (404),
- jakýkoli jiný repozitář vrátí stejný ukázkový obsah se jménem z odkazu.
"""

from app.modules.projects.github_client import (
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


class FakeGitHubClient:
    """Stejné rozhraní jako GitHubClient (get_repository, get_tree, get_blob)."""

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

    def get_tree(self, ref: RepoRef, branch: str) -> RepoTree:
        entries = [TreeEntry(path="app", type="tree", sha="app")]
        entries += [
            TreeEntry(path=path, type="blob", sha=path, size=len(content))
            for path, content in FAKE_FILES.items()
        ]
        return RepoTree(entries=entries)

    def get_blob(self, ref: RepoRef, sha: str) -> bytes:
        return FAKE_FILES[sha]
