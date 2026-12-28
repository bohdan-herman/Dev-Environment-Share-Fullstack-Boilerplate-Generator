"""Testy API projektů (/api/projects). GitHub je nahrazen falešným klientem."""

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.database import get_db
from app.core.errors import AppError
from app.core.security import create_access_token
from app.main import create_app
from app.modules.github_account.dependencies import get_user_github_client
from app.modules.projects.github_client import (
    BranchInfo,
    BranchNotFoundError,
    CommitInfo,
    GitHubRateLimitError,
    GitHubUnavailableError,
    RepoMetadata,
    RepositoryNotFoundError,
    RepoTree,
    TreeEntry,
)
from app.modules.projects.models import Project
from app.modules.projects.url_parser import RepoRef
from app.modules.users.models import User

URL = "/api/projects"
FASTAPI_URL = "https://github.com/fastapi/fastapi"


class FakeGitHub:
    """Náhrada GitHubu: zná jen repozitáře, které do ní test vloží."""

    def __init__(self) -> None:
        self.repos: dict[str, RepoMetadata] = {}
        self.files: dict[str, bytes] = {}
        self.error: AppError | None = None
        self.calls: list[str] = []
        # Větve: název → SHA posledního commitu. Prázdný slovník = repozitář bez commitů.
        self.branches: dict[str, str] = {"main": "a" * 40, "vyvoj": "b" * 40}

    def add(self, owner: str, name: str, **fields) -> RepoMetadata:
        metadata = RepoMetadata(
            owner=owner,
            name=name,
            html_url=f"https://github.com/{owner}/{name}",
            description=fields.get("description", "Popis projektu"),
            primary_language=fields.get("primary_language", "Python"),
            license_spdx=fields.get("license_spdx", "MIT"),
            stars=fields.get("stars", 42),
            default_branch="main",
            archived=False,
        )
        self.repos[metadata.ref.key] = metadata
        return metadata

    def get_repository(self, ref: RepoRef) -> RepoMetadata:
        self.calls.append(f"repo {ref.full_name}")
        if self.error:
            raise self.error
        if ref.key not in self.repos:
            raise RepositoryNotFoundError()
        return self.repos[ref.key]

    def get_branches(self, ref: RepoRef) -> list[BranchInfo]:
        self.calls.append(f"branches {ref.full_name}")
        if self.error:
            raise self.error
        return [BranchInfo(name=name, sha=sha) for name, sha in sorted(self.branches.items())]

    def get_commit(self, ref: RepoRef, branch: str) -> CommitInfo | None:
        self.calls.append(f"commit {ref.full_name}@{branch}")
        if not self.branches:
            return None
        if branch not in self.branches:
            raise BranchNotFoundError()
        return CommitInfo(
            sha=self.branches[branch],
            message=f"Úprava ve větvi {branch}",
            author="Jan Novák",
            date=datetime(2026, 12, 1, 9, 30, tzinfo=UTC),
        )

    def get_tree(self, ref: RepoRef, commit: str) -> RepoTree:
        self.calls.append(f"tree {ref.full_name}@{commit}")
        return RepoTree(
            entries=[
                TreeEntry(path=path, type="blob", sha=path, size=len(content))
                for path, content in self.files.items()
            ]
        )

    def get_blob(self, ref: RepoRef, sha: str) -> bytes:
        self.calls.append(f"blob {sha}")
        return self.files[sha]


@pytest.fixture
def github() -> FakeGitHub:
    fake = FakeGitHub()
    fake.add("fastapi", "fastapi")
    fake.files = {"README.md": b"# FastAPI\n", "requirements.txt": b"fastapi\n", "app.py": b""}
    return fake


@pytest.fixture
def api(settings: Settings, db_session: Session, github: FakeGitHub) -> Iterator[TestClient]:
    app = create_app(settings)
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_user_github_client] = lambda: github
    with TestClient(app) as client:
        yield client


def make_user(db: Session, name: str) -> User:
    user = User(email=f"{name}@example.cz", username=name, password_hash="hash")
    db.add(user)
    db.flush()
    return user


@pytest.fixture
def jan(db_session: Session) -> User:
    return make_user(db_session, "jan")


@pytest.fixture
def eva(db_session: Session) -> User:
    return make_user(db_session, "eva")


def auth(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user.id).token}"}


def add_project(api: TestClient, user: User, repo_url: str = FASTAPI_URL):
    return api.post(URL, json={"repo_url": repo_url}, headers=auth(user))


# --- Přidání projektu ----------------------------------------------------------


def test_create_project_returns_201_with_detail(api: TestClient, jan: User) -> None:
    response = add_project(api, jan)

    assert response.status_code == 201
    body = response.json()
    assert body["repo_url"] == FASTAPI_URL
    assert body["full_name"] == "fastapi/fastapi"
    assert body["owner_id"] == str(jan.id)
    assert body["description"] == "Popis projektu"
    assert body["primary_language"] == "Python"
    assert body["license_spdx"] == "MIT"
    assert body["stars"] == 42
    assert body["status"] == "draft"
    assert body["default_branch"] == "main"
    assert [item["path"] for item in body["file_tree"]] == [
        "app.py",
        "README.md",
        "requirements.txt",
    ]
    assert [item["path"] for item in body["key_files"]] == [
        "README.md",
        "requirements.txt",
        "app.py",
    ]


def test_key_file_content_is_stored_but_not_returned(
    api: TestClient, jan: User, db_session: Session
) -> None:
    response = add_project(api, jan)

    assert "content" not in response.json()["key_files"][0]
    project = db_session.scalars(select(Project)).one()
    assert project.key_files[0]["content"] == "# FastAPI\n"


@pytest.mark.parametrize(
    "repo_url",
    [
        "github.com/fastapi/fastapi",
        "https://github.com/FastAPI/FastAPI.git",
        "git@github.com:fastapi/fastapi.git",
        "https://github.com/fastapi/fastapi/tree/master/docs",
    ],
)
def test_url_is_saved_in_canonical_form_from_github(
    api: TestClient, jan: User, repo_url: str
) -> None:
    response = add_project(api, jan, repo_url)

    assert response.status_code == 201
    assert response.json()["repo_url"] == FASTAPI_URL


def test_create_requires_login(api: TestClient, github: FakeGitHub) -> None:
    response = api.post(URL, json={"repo_url": FASTAPI_URL})

    assert response.status_code == 401
    assert github.calls == []


@pytest.mark.parametrize(
    "repo_url", ["", "https://gitlab.com/a/b", "https://github.com/fastapi", "nesmysl"]
)
def test_invalid_url_returns_422(
    api: TestClient, jan: User, github: FakeGitHub, repo_url: str
) -> None:
    response = add_project(api, jan, repo_url)

    assert response.status_code == 422
    detail = response.json()["error"]["details"][0]
    assert detail["field"] == "body.repo_url"
    assert "Value error" not in detail["message"]
    assert github.calls == []


def test_unknown_repository_returns_404(api: TestClient, jan: User) -> None:
    response = add_project(api, jan, "https://github.com/nikdo/nic")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "repository_not_found"


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (GitHubRateLimitError(), 503, "github_rate_limited"),
        (GitHubUnavailableError(), 502, "github_unavailable"),
    ],
)
def test_github_errors_are_passed_on(
    api: TestClient, jan: User, github: FakeGitHub, error: AppError, status: int, code: str
) -> None:
    github.error = error

    response = add_project(api, jan)

    assert response.status_code == status
    assert response.json()["error"]["code"] == code


def test_failed_creation_saves_nothing(
    api: TestClient, jan: User, github: FakeGitHub, db_session: Session
) -> None:
    github.error = GitHubUnavailableError()
    add_project(api, jan)

    assert db_session.scalars(select(Project)).all() == []


# --- Duplicity -----------------------------------------------------------------------


@pytest.mark.parametrize(
    "second_url", [FASTAPI_URL, "https://github.com/FASTAPI/fastapi", "github.com/fastapi/fastapi/"]
)
def test_duplicate_returns_409_without_calling_github(
    api: TestClient, jan: User, github: FakeGitHub, second_url: str
) -> None:
    first = add_project(api, jan)
    github.calls.clear()

    response = add_project(api, jan, second_url)

    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "project_exists"
    assert error["details"] == {"field": "repo_url", "project_id": first.json()["id"]}
    assert github.calls == []


def test_renamed_repository_is_detected_as_duplicate(
    api: TestClient, jan: User, github: FakeGitHub
) -> None:
    add_project(api, jan)
    # Starý název repozitáře vede (přes přesměrování GitHubu) na stejný repozitář.
    github.repos["stary/nazev"] = github.repos["fastapi/fastapi"]

    response = add_project(api, jan, "https://github.com/stary/nazev")

    assert response.status_code == 409


def test_other_user_can_add_same_repository(api: TestClient, jan: User, eva: User) -> None:
    add_project(api, jan)

    assert add_project(api, eva).status_code == 201


# --- Moje projekty -------------------------------------------------------------------


def test_list_returns_only_my_projects_newest_first(
    api: TestClient, jan: User, eva: User, github: FakeGitHub, db_session: Session
) -> None:
    github.add("fastapi", "typer")
    github.add("octocat", "hello-world")
    older = add_project(api, jan).json()["id"]
    newer = add_project(api, jan, "https://github.com/fastapi/typer").json()["id"]
    add_project(api, eva, "https://github.com/octocat/hello-world")
    # V testu běží vše v jedné transakci, kde now() vrací stejný čas – nastavíme ho ručně.
    for project_id, minute in ((older, 0), (newer, 5)):
        db_session.get(Project, uuid.UUID(project_id)).created_at = datetime(
            2026, 11, 22, 10, minute, tzinfo=UTC
        )
    db_session.flush()

    response = api.get(f"{URL}/mine", headers=auth(jan))

    assert response.status_code == 200
    assert [p["full_name"] for p in response.json()] == ["fastapi/typer", "fastapi/fastapi"]
    assert "file_tree" not in response.json()[0]


def test_list_is_empty_for_new_user(api: TestClient, jan: User) -> None:
    assert api.get(f"{URL}/mine", headers=auth(jan)).json() == []


def test_list_requires_login(api: TestClient) -> None:
    assert api.get(f"{URL}/mine").status_code == 401


# --- Detail --------------------------------------------------------------------------


def test_owner_sees_detail(api: TestClient, jan: User) -> None:
    project_id = add_project(api, jan).json()["id"]

    response = api.get(f"{URL}/{project_id}", headers=auth(jan))

    assert response.status_code == 200
    assert response.json()["id"] == project_id
    assert response.json()["key_files"]


def test_draft_of_other_user_is_hidden(api: TestClient, jan: User, eva: User) -> None:
    project_id = add_project(api, jan).json()["id"]

    response = api.get(f"{URL}/{project_id}", headers=auth(eva))

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "project_not_found"


def test_published_project_of_other_user_is_visible(
    api: TestClient, jan: User, eva: User, db_session: Session
) -> None:
    project_id = add_project(api, jan).json()["id"]
    db_session.get(Project, uuid.UUID(project_id)).status = "published"
    db_session.flush()

    assert api.get(f"{URL}/{project_id}", headers=auth(eva)).status_code == 200


@pytest.mark.parametrize("project_id", [str(uuid.uuid4()), "neni-uuid"])
def test_unknown_project(api: TestClient, jan: User, project_id: str) -> None:
    response = api.get(f"{URL}/{project_id}", headers=auth(jan))

    assert response.status_code in {404, 422}


def test_detail_requires_login(api: TestClient, jan: User) -> None:
    project_id = add_project(api, jan).json()["id"]

    assert api.get(f"{URL}/{project_id}").status_code == 401


# --- Smazání -------------------------------------------------------------------------


def test_owner_can_delete_project(api: TestClient, jan: User, db_session: Session) -> None:
    project_id = add_project(api, jan).json()["id"]

    response = api.delete(f"{URL}/{project_id}", headers=auth(jan))

    assert response.status_code == 204
    assert db_session.scalars(select(Project)).all() == []
    assert api.get(f"{URL}/{project_id}", headers=auth(jan)).status_code == 404


def test_project_can_be_added_again_after_deletion(api: TestClient, jan: User) -> None:
    project_id = add_project(api, jan).json()["id"]
    api.delete(f"{URL}/{project_id}", headers=auth(jan))

    assert add_project(api, jan).status_code == 201


def test_other_user_cannot_delete_published_project(
    api: TestClient, jan: User, eva: User, db_session: Session
) -> None:
    project_id = add_project(api, jan).json()["id"]
    db_session.get(Project, uuid.UUID(project_id)).status = "published"
    db_session.flush()

    response = api.delete(f"{URL}/{project_id}", headers=auth(eva))

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "not_project_owner"
    assert db_session.get(Project, uuid.UUID(project_id)) is not None


def test_other_user_cannot_delete_draft(api: TestClient, jan: User, eva: User) -> None:
    project_id = add_project(api, jan).json()["id"]

    assert api.delete(f"{URL}/{project_id}", headers=auth(eva)).status_code == 404
    assert api.get(f"{URL}/{project_id}", headers=auth(jan)).status_code == 200


def test_delete_requires_login(api: TestClient, jan: User) -> None:
    project_id = add_project(api, jan).json()["id"]

    assert api.delete(f"{URL}/{project_id}").status_code == 401


# --- Sledovaná větev a commit ------------------------------------------------------


def test_new_project_tracks_default_branch_and_its_commit(
    api: TestClient, jan: User, github: FakeGitHub
) -> None:
    body = add_project(api, jan).json()

    assert body["branch"] == "main"
    assert body["commit_sha"] == "a" * 40
    assert body["commit_message"] == "Úprava ve větvi main"
    assert body["commit_author"] == "Jan Novák"
    assert body["commit_date"].startswith("2026-12-01T09:30:00")
    assert body["commit_url"] == f"{FASTAPI_URL}/commit/{'a' * 40}"
    assert body["synced_at"]
    # Struktura se čte přesně z uloženého commitu, ne z „pohyblivé“ větve.
    assert f"tree fastapi/fastapi@{'a' * 40}" in github.calls


def test_project_can_track_other_branch(api: TestClient, jan: User) -> None:
    response = api.post(URL, json={"repo_url": FASTAPI_URL, "branch": " vyvoj "}, headers=auth(jan))

    assert response.status_code == 201
    assert response.json()["branch"] == "vyvoj"
    assert response.json()["commit_sha"] == "b" * 40


def test_unknown_branch_returns_404_and_saves_nothing(
    api: TestClient, jan: User, db_session: Session
) -> None:
    response = api.post(URL, json={"repo_url": FASTAPI_URL, "branch": "neni"}, headers=auth(jan))

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "branch_not_found"
    assert db_session.scalars(select(Project)).all() == []


def test_empty_branch_name_is_rejected(api: TestClient, jan: User) -> None:
    response = api.post(URL, json={"repo_url": FASTAPI_URL, "branch": "  "}, headers=auth(jan))

    assert response.status_code == 422


def test_empty_repository_has_no_commit_and_no_files(
    api: TestClient, jan: User, github: FakeGitHub
) -> None:
    github.branches = {}

    body = add_project(api, jan).json()

    assert body["commit_sha"] is None
    assert body["commit_url"] is None
    assert body["file_tree"] == []
    assert not any(call.startswith("tree") for call in github.calls)


# --- Větve repozitáře -----------------------------------------------------------


def test_branches_default_first_and_current_marked(
    api: TestClient, jan: User, github: FakeGitHub
) -> None:
    github.branches = {"alfa": "c" * 40, "main": "a" * 40, "vyvoj": "b" * 40}
    project_id = add_project(api, jan).json()["id"]

    response = api.get(f"{URL}/{project_id}/branches", headers=auth(jan))

    assert response.status_code == 200
    assert response.json() == [
        {"name": "main", "sha": "a" * 40, "is_default": True, "is_current": True},
        {"name": "alfa", "sha": "c" * 40, "is_default": False, "is_current": False},
        {"name": "vyvoj", "sha": "b" * 40, "is_default": False, "is_current": False},
    ]


def test_branches_of_hidden_project(api: TestClient, jan: User, eva: User) -> None:
    project_id = add_project(api, jan).json()["id"]

    assert api.get(f"{URL}/{project_id}/branches", headers=auth(eva)).status_code == 404
    assert api.get(f"{URL}/{project_id}/branches").status_code == 401


# --- Aktualizace z GitHubu -------------------------------------------------------


def sync(api: TestClient, user: User, project_id: str, **body):
    return api.post(f"{URL}/{project_id}/sync", json=body or None, headers=auth(user))


def test_sync_without_new_commit_does_not_read_files_again(
    api: TestClient, jan: User, github: FakeGitHub
) -> None:
    created = add_project(api, jan).json()
    github.calls.clear()
    github.repos["fastapi/fastapi"] = RepoMetadata(
        **{**github.repos["fastapi/fastapi"].__dict__, "stars": 50}
    )

    response = sync(api, jan, created["id"])

    assert response.status_code == 200
    body = response.json()
    assert body["changed"] is False
    assert body["project"]["commit_sha"] == created["commit_sha"]
    # Metadata se obnoví vždy, struktura jen při novém commitu.
    assert body["project"]["stars"] == 50
    assert body["project"]["synced_at"] > created["synced_at"]
    assert not any(call.startswith(("tree", "blob")) for call in github.calls)


def test_sync_loads_new_commit(api: TestClient, jan: User, github: FakeGitHub) -> None:
    project_id = add_project(api, jan).json()["id"]
    github.branches["main"] = "d" * 40
    github.files["Dockerfile"] = b"FROM python:3.12\n"

    body = sync(api, jan, project_id).json()

    assert body["changed"] is True
    assert body["project"]["commit_sha"] == "d" * 40
    assert "Dockerfile" in [item["path"] for item in body["project"]["key_files"]]


def test_sync_switches_branch(api: TestClient, jan: User) -> None:
    project_id = add_project(api, jan).json()["id"]

    body = sync(api, jan, project_id, branch="vyvoj").json()

    assert body["changed"] is True
    assert body["project"]["branch"] == "vyvoj"
    assert body["project"]["commit_sha"] == "b" * 40
    assert api.get(f"{URL}/{project_id}", headers=auth(jan)).json()["branch"] == "vyvoj"


def test_sync_to_unknown_branch_keeps_project(api: TestClient, jan: User) -> None:
    created = add_project(api, jan).json()

    response = sync(api, jan, created["id"], branch="neni")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "branch_not_found"
    detail = api.get(f"{URL}/{created['id']}", headers=auth(jan)).json()
    assert (detail["branch"], detail["commit_sha"]) == ("main", created["commit_sha"])


def test_sync_of_project_without_known_commit(
    api: TestClient, jan: User, db_session: Session
) -> None:
    """Projekt přidaný před sledováním commitů (commit_sha je prázdné) se načte celý."""
    project_id = add_project(api, jan).json()["id"]
    project = db_session.get(Project, uuid.UUID(project_id))
    assert project is not None
    project.commit_sha = None
    db_session.flush()

    body = sync(api, jan, project_id).json()

    assert body["changed"] is True
    assert body["project"]["commit_sha"] == "a" * 40


def test_only_owner_can_sync(api: TestClient, jan: User, eva: User, db_session: Session) -> None:
    project_id = add_project(api, jan).json()["id"]
    assert sync(api, eva, project_id).status_code == 404

    project = db_session.get(Project, uuid.UUID(project_id))
    assert project is not None
    project.status = "published"
    db_session.flush()

    response = sync(api, eva, project_id)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "not_project_owner"
    assert api.post(f"{URL}/{project_id}/sync").status_code == 401


def test_sync_passes_on_github_errors(api: TestClient, jan: User, github: FakeGitHub) -> None:
    project_id = add_project(api, jan).json()["id"]
    github.error = GitHubRateLimitError()

    assert sync(api, jan, project_id).status_code == 503


def test_manual_sync_clears_automatic_update_error(
    api: TestClient, jan: User, db_session: Session
) -> None:
    project_id = add_project(api, jan).json()["id"]
    project = db_session.get(Project, uuid.UUID(project_id))
    assert project is not None
    project.sync_error = "Repozitář neexistuje nebo není veřejný."
    db_session.flush()
    assert api.get(f"{URL}/{project_id}", headers=auth(jan)).json()["sync_error"]

    body = sync(api, jan, project_id).json()

    assert body["project"]["sync_error"] is None


# --- Limit projektů na uživatele ----------------------------------------------------


@pytest.fixture
def limit_three(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "max_projects_per_user", 3)


def add_repos(api: TestClient, github: FakeGitHub, user: User, count: int) -> None:
    for index in range(count):
        github.add("jan", f"repo{index}")
        assert add_project(api, user, f"https://github.com/jan/repo{index}").status_code == 201


def test_quota_counts_my_projects(api: TestClient, jan: User, github: FakeGitHub) -> None:
    add_repos(api, github, jan, 2)

    response = api.get(f"{URL}/quota", headers=auth(jan))

    assert response.status_code == 200
    assert response.json() == {"used": 2, "limit": 20, "remaining": 18}


def test_quota_requires_login(api: TestClient) -> None:
    assert api.get(f"{URL}/quota").status_code == 401


@pytest.mark.usefixtures("limit_three")
def test_project_over_limit_is_rejected_without_calling_github(
    api: TestClient, jan: User, github: FakeGitHub, db_session: Session
) -> None:
    add_repos(api, github, jan, 3)
    github.calls.clear()

    response = add_project(api, jan)

    assert response.status_code == 403
    error = response.json()["error"]
    assert error["code"] == "project_limit_reached"
    assert error["details"] == {"limit": 3}
    assert "nejvýše 3 projektů" in error["message"]
    assert github.calls == []
    assert len(db_session.scalars(select(Project)).all()) == 3


@pytest.mark.usefixtures("limit_three")
def test_limit_is_per_user(api: TestClient, jan: User, eva: User, github: FakeGitHub) -> None:
    add_repos(api, github, jan, 3)

    assert add_project(api, eva).status_code == 201
    assert api.get(f"{URL}/quota", headers=auth(jan)).json()["remaining"] == 0


@pytest.mark.usefixtures("limit_three")
def test_deleting_project_frees_a_slot(api: TestClient, jan: User, github: FakeGitHub) -> None:
    add_repos(api, github, jan, 3)
    first = api.get(f"{URL}/mine", headers=auth(jan)).json()[0]["id"]

    api.delete(f"{URL}/{first}", headers=auth(jan))

    assert add_project(api, jan).status_code == 201
