"""Falešný GitHub pro end-to-end testy a ukázky bez internetu.

Zapíná se proměnnou GITHUB_FAKE=true (v produkci zakázáno). Místo volání GitHub API
vrací pevně daný ukázkový repozitář – testy tak nezávisí na síti ani na limitu požadavků.

- repozitář, jehož název obsahuje "neexistuje", se tváří jako neexistující (404),
- repozitář, jehož název obsahuje "react" nebo "node", je projekt v Reactu nebo v Node.js,
- jakýkoli jiný repozitář vrátí stejný ukázkový projekt v Pythonu se jménem z odkazu,
- má větve "main" a "vyvoj"; commit každé větve má stálé SHA odvozené z názvu.
"""

import hashlib
from datetime import UTC, datetime

from app.modules.projects.github_client import (
    BranchInfo,
    BranchNotFoundError,
    CommitInfo,
    RateLimit,
    RepoMetadata,
    RepositoryNotFoundError,
    RepoTree,
    TreeEntry,
    UserRepository,
)
from app.modules.projects.url_parser import RepoRef

FAKE_FILES: dict[str, bytes] = {
    "README.md": "# Ukázkový projekt\n\nSpuštění: `pip install -r requirements.txt`\n".encode(),
    "requirements.txt": b"fastapi\nuvicorn\n",
    "Dockerfile": b'FROM python:3.12-slim\nCMD ["uvicorn", "app.main:app"]\n',
    "app/main.py": b"from fastapi import FastAPI\n\napp = FastAPI()\n",
}

FAKE_REACT_FILES: dict[str, bytes] = {
    "README.md": "# Osobní web\n\nSpuštění: `npm install` a `npm run dev`\n".encode(),
    "package.json": b"""{
  "name": "portfolio",
  "private": true,
  "type": "module",
  "scripts": { "dev": "vite", "build": "vite build" },
  "dependencies": { "react": "^19.0.0", "react-dom": "^19.0.0" },
  "devDependencies": { "vite": "^8.0.0" }
}
""",
    "index.html": b'<div id="root"></div>\n<script type="module" src="/src/main.jsx"></script>\n',
    "src/main.jsx": b"""import { createRoot } from 'react-dom/client'

createRoot(document.getElementById('root')).render('Portfolio')
""",
}

FAKE_NODE_FILES: dict[str, bytes] = {
    "README.md": "# Chat\n\nSpuštění: `npm install` a `npm start`\n".encode(),
    "package.json": b"""{
  "name": "chat",
  "private": true,
  "scripts": { "start": "node server.js" },
  "dependencies": { "express": "^5.0.0" }
}
""",
    "server.js": b"""const app = require('express')()

app.listen(process.env.PORT || 3000)
""",
}


def fake_project(ref: RepoRef) -> tuple[str, dict[str, bytes]]:
    """Hlavní jazyk a soubory ukázkového repozitáře podle jeho názvu."""
    name = ref.name.lower()
    if "react" in name:
        return "JavaScript", FAKE_REACT_FILES
    if "node" in name:
        return "JavaScript", FAKE_NODE_FILES
    return "Python", FAKE_FILES


FAKE_BRANCHES = ("main", "vyvoj")

# Repozitáře „připojeného“ uživatele (seznam při přidání projektu).
FAKE_USER_REPOSITORIES = (
    ("todo-api", "REST API pro úkoly ve FastAPI", "Python", 12),
    ("portfolio", "Osobní web v Reactu", "TypeScript", 4),
    ("chat-server", "Chat přes WebSockety", "JavaScript", 7),
)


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
            primary_language=fake_project(ref)[0],
            license_spdx="MIT",
            stars=42,
            default_branch="main",
            archived=False,
        )

    def get_rate_limit(self) -> RateLimit:
        return RateLimit(limit=5000, remaining=4990, reset_at=datetime(2030, 1, 1, tzinfo=UTC))

    def list_user_repositories(self) -> list[UserRepository]:
        return [
            UserRepository(
                full_name=f"e2e-uzivatel/{name}",
                html_url=f"https://github.com/e2e-uzivatel/{name}",
                description=description,
                language=language,
                stars=stars,
                updated_at=datetime(2026, 11, 30, tzinfo=UTC),
                fork=False,
            )
            for name, description, language, stars in FAKE_USER_REPOSITORIES
        ]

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
        files = fake_project(ref)[1]
        folders = sorted({path.rpartition("/")[0] for path in files} - {""})
        entries = [TreeEntry(path=folder, type="tree", sha=folder) for folder in folders]
        entries += [
            TreeEntry(path=path, type="blob", sha=path, size=len(content))
            for path, content in files.items()
        ]
        return RepoTree(entries=entries)

    def get_blob(self, ref: RepoRef, sha: str) -> bytes:
        return fake_project(ref)[1][sha]
