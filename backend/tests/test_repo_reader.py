"""Testy načtení struktury repozitáře a klíčových souborů. GitHub je mockovaný (respx)."""

import base64
from collections.abc import Iterator

import pytest
import respx

from app.core.config import get_settings
from app.modules.projects import repo_reader
from app.modules.projects.github_client import (
    GitHubClient,
    GitHubUnavailableError,
    RepoMetadata,
    TreeEntry,
    create_http_client,
)
from app.modules.projects.repo_reader import (
    build_file_tree,
    read_repository,
    select_key_files,
)
from app.modules.projects.url_parser import RepoRef

API = "https://api.github.com"
REPO = "/repos/jan/projekt"
METADATA = RepoMetadata(
    owner="jan",
    name="projekt",
    html_url="https://github.com/jan/projekt",
    description=None,
    primary_language="Python",
    license_spdx="MIT",
    stars=1,
    default_branch="main",
    archived=False,
)


def blob(path: str, size: int = 100) -> TreeEntry:
    return TreeEntry(path=path, type="blob", sha=f"sha-{path}", size=size)


def folder(path: str) -> TreeEntry:
    return TreeEntry(path=path, type="tree", sha=f"sha-{path}")


def paths(entries: list[TreeEntry]) -> list[str]:
    return [entry.path for entry in entries]


def tree_json(entries: list[TreeEntry], truncated: bool = False) -> dict:
    return {
        "sha": "root",
        "truncated": truncated,
        "tree": [
            {"path": e.path, "type": e.type, "sha": e.sha, "mode": "100644", "size": e.size}
            for e in entries
        ],
    }


def blob_json(content: bytes) -> dict:
    return {"encoding": "base64", "content": base64.b64encode(content).decode(), "size": 1}


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch) -> Iterator[respx.MockRouter]:
    monkeypatch.setattr(get_settings(), "github_token", None)
    with respx.mock(base_url=API, assert_all_called=False) as router:
        yield router


@pytest.fixture
def github(api: respx.MockRouter) -> Iterator[GitHubClient]:
    with create_http_client() as http:
        yield GitHubClient(http)


# --- Výběr klíčových souborů -------------------------------------------------


def test_selects_known_files_in_root() -> None:
    entries = [
        blob("README.md"),
        blob("package.json"),
        blob("requirements.txt"),
        blob("Dockerfile"),
        blob(".env.example"),
        blob("utils.py"),
        blob("logo.png"),
        folder("src"),
    ]

    assert paths(select_key_files(entries)) == [
        "README.md",
        "package.json",
        "requirements.txt",
        "Dockerfile",
        ".env.example",
    ]


@pytest.mark.parametrize(
    "name", ["README", "readme.md", "README.rst", "Readme.txt", "PACKAGE.JSON", "dockerfile"]
)
def test_names_are_case_insensitive(name: str) -> None:
    assert paths(select_key_files([blob(name)])) == [name]


def test_selects_files_in_subfolders_of_monorepo() -> None:
    entries = [
        blob("backend/requirements.txt"),
        blob("frontend/package.json"),
        blob("apps/web/package.json"),
        blob("apps/web/src/package.json"),  # hloubka 3 – už ne
    ]

    assert paths(select_key_files(entries)) == [
        "backend/requirements.txt",
        "frontend/package.json",
        "apps/web/package.json",
    ]


def test_root_files_come_first_then_by_priority() -> None:
    entries = [
        blob("frontend/package.json"),
        blob("Makefile"),
        blob("Dockerfile"),
        blob("README.md"),
    ]

    assert paths(select_key_files(entries)) == [
        "README.md",
        "Dockerfile",
        "Makefile",
        "frontend/package.json",
    ]


def test_code_comes_last_and_is_limited() -> None:
    """Z nastavení a vstupního souboru se pozná port a proměnné, nesmí ale vytlačit ostatní."""
    entries = [
        blob("app.py"),
        blob("main.py"),
        blob("web/settings.py"),
        blob("server.js"),
        blob("index.js"),
        blob("api/web/package.json"),
        blob("Procfile"),
        blob("tests/config.py"),
        blob("a/b/c/settings.py"),
    ]

    assert paths(select_key_files(entries)) == [
        "Procfile",
        "api/web/package.json",
        "web/settings.py",
        "app.py",
        "main.py",
        "server.js",
    ]


def test_code_does_not_replace_other_files(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(repo_reader, "MAX_KEY_FILES", 2)
    entries = [blob("app.py"), blob("a/package.json"), blob("b/package.json")]

    assert paths(select_key_files(entries)) == ["a/package.json", "b/package.json"]


def test_readme_only_from_root() -> None:
    entries = [blob("README.md"), blob("backend/README.md"), blob("docs/README.md")]

    assert paths(select_key_files(entries)) == ["README.md"]


@pytest.mark.parametrize(
    "path",
    [
        "node_modules/react/package.json",
        "frontend/node_modules/x/package.json",
        ".venv/pyproject.toml",
        "vendor/lib/package.json",
        "dist/package.json",
        "examples/demo/package.json",
        "docs/requirements.txt",
        "tests/Dockerfile",
    ],
)
def test_ignored_folders_are_skipped(path: str) -> None:
    assert select_key_files([blob(path)]) == []


def test_folder_named_like_key_file_is_not_selected() -> None:
    assert select_key_files([folder("Dockerfile")]) == []


def test_number_of_key_files_is_limited(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(repo_reader, "MAX_KEY_FILES", 3)
    entries = [blob(f"app{i}/package.json") for i in range(10)]

    assert len(select_key_files(entries)) == 3


# --- Struktura (strom souborů) -------------------------------------------------


def test_file_tree_is_sorted_and_skips_dependencies() -> None:
    entries = [
        blob("src/main.py", 120),
        folder("src"),
        folder("node_modules"),
        blob("node_modules/react/index.js"),
        folder("tests"),
        blob("tests/test_main.py", 50),
        blob("README.md", 10),
        TreeEntry(path="lib", type="commit", sha="submodul"),
    ]

    tree, cut = build_file_tree(entries)

    assert tree == [
        {"path": "README.md", "type": "file", "size": 10},
        {"path": "src", "type": "dir", "size": None},
        {"path": "src/main.py", "type": "file", "size": 120},
        {"path": "tests", "type": "dir", "size": None},
        {"path": "tests/test_main.py", "type": "file", "size": 50},
    ]
    assert cut is False


def test_file_tree_is_limited(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(repo_reader, "MAX_TREE_ENTRIES", 5)

    tree, cut = build_file_tree([blob(f"soubor{i:02}.txt") for i in range(20)])

    assert len(tree) == 5
    assert tree[0]["path"] == "soubor00.txt"
    assert cut is True


# --- Načtení repozitáře z GitHubu ----------------------------------------------


def test_read_repository(api: respx.MockRouter, github: GitHubClient) -> None:
    entries = [blob("README.md", 13), blob("package.json", 20), blob("src/utils.js", 99)]
    tree_route = api.get(f"{REPO}/git/trees/main").respond(200, json=tree_json(entries))
    api.get(f"{REPO}/git/blobs/sha-README.md").respond(200, json=blob_json(b"# Projekt\n"))
    api.get(f"{REPO}/git/blobs/sha-package.json").respond(200, json=blob_json(b'{"name":"x"}'))

    snapshot = read_repository(github, METADATA)

    assert tree_route.calls.last.request.url.params["recursive"] == "1"
    assert [item["path"] for item in snapshot.file_tree] == [
        "package.json",
        "README.md",
        "src/utils.js",
    ]
    assert snapshot.key_files == [
        {
            "path": "README.md",
            "size": 13,
            "content": "# Projekt\n",
            "truncated": False,
            "skipped": None,
        },
        {
            "path": "package.json",
            "size": 20,
            "content": '{"name":"x"}',
            "truncated": False,
            "skipped": None,
        },
    ]
    assert snapshot.tree_truncated is False


def test_diacritics_in_file_are_kept(api: respx.MockRouter, github: GitHubClient) -> None:
    api.get(f"{REPO}/git/trees/main").respond(200, json=tree_json([blob("README.md")]))
    text = "# Žluťoučký kůň 🐎\n"
    api.get(f"{REPO}/git/blobs/sha-README.md").respond(200, json=blob_json(text.encode()))

    assert read_repository(github, METADATA).key_files[0]["content"] == text


def test_github_truncated_tree_is_reported(api: respx.MockRouter, github: GitHubClient) -> None:
    api.get(f"{REPO}/git/trees/main").respond(200, json=tree_json([], truncated=True))

    assert read_repository(github, METADATA).tree_truncated is True


@pytest.mark.parametrize("status", [404, 409])
def test_empty_repository_or_missing_branch(
    api: respx.MockRouter, github: GitHubClient, status: int
) -> None:
    api.get(f"{REPO}/git/trees/main").respond(status, json={"message": "Git Repository is empty."})

    snapshot = read_repository(github, METADATA)

    assert snapshot.file_tree == []
    assert snapshot.key_files == []


def test_branch_with_slash_is_encoded(api: respx.MockRouter, github: GitHubClient) -> None:
    route = api.get(f"{REPO}/git/trees/release%2F1.0").respond(200, json=tree_json([]))

    github.get_tree(RepoRef(owner="jan", name="projekt"), "release/1.0")

    assert route.called


def test_long_file_is_truncated(
    api: respx.MockRouter, github: GitHubClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(repo_reader, "MAX_FILE_BYTES", 10)
    api.get(f"{REPO}/git/trees/main").respond(200, json=tree_json([blob("README.md", 30)]))
    api.get(f"{REPO}/git/blobs/sha-README.md").respond(
        200, json=blob_json("123456789ř a ještě mnohem víc textu".encode())
    )

    key_file = read_repository(github, METADATA).key_files[0]

    # Půlka znaku "ř" na hranici 10 bajtů se zahodí.
    assert key_file["content"] == "123456789"
    assert key_file["truncated"] is True


def test_huge_file_is_not_downloaded(api: respx.MockRouter, github: GitHubClient) -> None:
    api.get(f"{REPO}/git/trees/main").respond(
        200, json=tree_json([blob("package.json", 5_000_000)])
    )
    blob_route = api.get(f"{REPO}/git/blobs/sha-package.json")

    key_file = read_repository(github, METADATA).key_files[0]

    assert key_file["content"] is None
    assert key_file["skipped"] == "too_large"
    assert not blob_route.called


@pytest.mark.parametrize(
    "content", [b"\x89PNG\r\n\x1a\n\x00\x00binarni", b"\xff\xfe\xfdneplatne utf-8"]
)
def test_binary_file_is_skipped(
    api: respx.MockRouter, github: GitHubClient, content: bytes
) -> None:
    api.get(f"{REPO}/git/trees/main").respond(200, json=tree_json([blob("Dockerfile")]))
    api.get(f"{REPO}/git/blobs/sha-Dockerfile").respond(200, json=blob_json(content))

    key_file = read_repository(github, METADATA).key_files[0]

    assert key_file["content"] is None
    assert key_file["skipped"] == "binary"


def test_unexpected_blob_encoding(api: respx.MockRouter, github: GitHubClient) -> None:
    api.get(f"{REPO}/git/blobs/abc").respond(200, json={"encoding": "utf-8", "content": "x"})

    with pytest.raises(GitHubUnavailableError):
        github.get_blob(RepoRef(owner="jan", name="projekt"), "abc")


def test_invalid_tree_response(api: respx.MockRouter, github: GitHubClient) -> None:
    api.get(f"{REPO}/git/trees/main").respond(200, json={"tree": [{"path": "bez typu"}]})

    with pytest.raises(GitHubUnavailableError):
        github.get_tree(RepoRef(owner="jan", name="projekt"), "main")


def test_read_repository_at_commit(api: respx.MockRouter, github: GitHubClient) -> None:
    sha = "c" * 40
    route = api.get(f"{REPO}/git/trees/{sha}").respond(200, json=tree_json([]))

    read_repository(github, METADATA, sha)

    assert route.called
