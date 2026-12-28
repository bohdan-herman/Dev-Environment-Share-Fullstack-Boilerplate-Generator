"""Načtení struktury repozitáře a jeho klíčových souborů.

Z celého stromu souborů se uloží jen omezená část (struktura) a obsah několika
souborů, ze kterých jde poznat, jak projekt spustit (README, package.json,
requirements.txt, Dockerfile…). Ve výstupu 2 z nich umělá inteligence vygeneruje
popis a konfiguraci – repozitář se tak nemusí stahovat znovu.
"""

from dataclasses import asdict, dataclass, field
from pathlib import PurePosixPath

from app.modules.projects.github_client import GitHubClient, RepoMetadata, TreeEntry

# --- Limity ------------------------------------------------------------------

MAX_TREE_ENTRIES = 2000  # kolik položek stromu se uloží
MAX_KEY_FILES = 15  # kolik klíčových souborů se načte
MAX_CODE_FILES = 4  # kolik z nich smí být soubory s kódem
MAX_FILE_BYTES = 50_000  # delší obsah se ořízne
MAX_DOWNLOAD_BYTES = 1_000_000  # větší soubory se vůbec nestahují
MAX_KEY_FILE_DEPTH = 2  # např. frontend/package.json (hloubka 1), apps/web/package.json (2)

# --- Výběr klíčových souborů -----------------------------------------------

# Název souboru (malými písmeny) → priorita (menší = důležitější).
KEY_FILE_PRIORITY: dict[str, int] = {
    "readme.md": 0,
    "readme": 0,
    "readme.rst": 0,
    "readme.txt": 0,
    "package.json": 1,
    "requirements.txt": 1,
    "pyproject.toml": 1,
    "dockerfile": 2,
    "docker-compose.yml": 2,
    "docker-compose.yaml": 2,
    "compose.yml": 2,
    "compose.yaml": 2,
    ".env.example": 3,
    ".env.sample": 3,
    ".env.template": 3,
    "setup.py": 4,
    "setup.cfg": 4,
    "pipfile": 4,
    "requirements-dev.txt": 4,
    "vite.config.ts": 5,
    "vite.config.js": 5,
    "next.config.js": 5,
    "next.config.mjs": 5,
    "manage.py": 5,
    "procfile": 5,
    "makefile": 6,
    ".nvmrc": 6,
    ".python-version": 6,
}

# Kód, ze kterého jde poznat port, proměnné a přepínání vývojového režimu. Zařadí se až za
# ostatní soubory, když na něj zbude místo.
CODE_FILE_PRIORITY: dict[str, int] = {
    "settings.py": 0,
    "config.py": 0,
    "server.js": 1,
    "server.ts": 1,
    "app.py": 1,
    "main.py": 1,
    "app.js": 2,
    "index.js": 2,
}

# README má smysl jen v kořeni – v podsložkách bývají dokumentace knihoven.
ROOT_ONLY = {"readme.md", "readme", "readme.rst", "readme.txt"}

# Složky se závislostmi, sestavením nebo cachí – ve struktuře ani mezi klíčovými soubory.
IGNORED_DIRS = {
    ".git",
    ".venv",
    "venv",
    "env",
    "node_modules",
    "vendor",
    "dist",
    "build",
    "__pycache__",
    ".next",
    "coverage",
    "site-packages",
}

# Ve struktuře zůstávají, ale klíčové soubory z nich nejsou (ukázky, dokumentace, testy).
KEY_FILE_IGNORED_DIRS = IGNORED_DIRS | {"examples", "example", "docs", "test", "tests"}


@dataclass(frozen=True)
class KeyFile:
    path: str
    size: int
    content: str | None
    # True = obsah byl oříznut na MAX_FILE_BYTES.
    truncated: bool = False
    # Důvod, proč obsah chybí: "too_large" nebo "binary".
    skipped: str | None = None


@dataclass(frozen=True)
class RepoSnapshot:
    """Uložitelný otisk repozitáře (ukládá se jako JSON do databáze)."""

    file_tree: list[dict] = field(default_factory=list)
    key_files: list[dict] = field(default_factory=list)
    # Strom je neúplný – buď ho zkrátil GitHub, nebo limit MAX_TREE_ENTRIES.
    tree_truncated: bool = False


def _in_dirs(path: PurePosixPath, dirs: set[str]) -> bool:
    """Leží cesta uvnitř některé ze složek?"""
    return any(part.lower() in dirs for part in path.parts[:-1])


def select_key_files(entries: list[TreeEntry]) -> list[TreeEntry]:
    """Vybere klíčové soubory: nejdřív kořen, pak podle priority a hloubky, nakonec kód."""
    candidates: list[tuple[int, int, str, TreeEntry]] = []
    code: list[tuple[int, int, str, TreeEntry]] = []
    for entry in entries:
        if entry.type != "blob":
            continue
        path = PurePosixPath(entry.path)
        name = path.name.lower()
        depth = len(path.parts) - 1
        if depth > MAX_KEY_FILE_DEPTH or _in_dirs(path, KEY_FILE_IGNORED_DIRS):
            continue
        if name in CODE_FILE_PRIORITY:
            code.append((CODE_FILE_PRIORITY[name], depth, entry.path.lower(), entry))
        if name not in KEY_FILE_PRIORITY:
            continue
        if name in ROOT_ONLY and depth > 0:
            continue
        candidates.append((depth, KEY_FILE_PRIORITY[name], entry.path.lower(), entry))

    candidates.sort(key=lambda item: item[:3])
    code.sort(key=lambda item: item[:3])
    selected = candidates + code[:MAX_CODE_FILES]
    return [entry for *_, entry in selected[:MAX_KEY_FILES]]


def build_file_tree(entries: list[TreeEntry]) -> tuple[list[dict], bool]:
    """Zkrácený strom: bez ignorovaných složek, seřazený, nejvýše MAX_TREE_ENTRIES položek."""
    visible = [
        entry
        for entry in entries
        if entry.type in {"blob", "tree"}
        and not _in_dirs(PurePosixPath(entry.path), IGNORED_DIRS)
        and PurePosixPath(entry.path).name.lower() not in IGNORED_DIRS
    ]
    visible.sort(key=lambda entry: entry.path.lower())
    tree = [
        {"path": entry.path, "type": "file" if entry.type == "blob" else "dir", "size": entry.size}
        for entry in visible[:MAX_TREE_ENTRIES]
    ]
    return tree, len(visible) > MAX_TREE_ENTRIES


def _decode(data: bytes) -> tuple[str | None, bool, str | None]:
    """Převede obsah na text. Vrací (text, oříznuto, důvod_přeskočení)."""
    if b"\x00" in data[:8000]:
        return None, False, "binary"
    truncated = len(data) > MAX_FILE_BYTES
    try:
        # Při oříznutí může na konci zůstat půlka vícebajtového znaku – ta se zahodí.
        text = data[:MAX_FILE_BYTES].decode("utf-8", errors="ignore" if truncated else "strict")
    except UnicodeDecodeError:
        return None, False, "binary"
    return text, truncated, None


def read_key_file(client: GitHubClient, metadata: RepoMetadata, entry: TreeEntry) -> KeyFile:
    size = entry.size or 0
    if size > MAX_DOWNLOAD_BYTES:
        return KeyFile(path=entry.path, size=size, content=None, skipped="too_large")
    content, truncated, skipped = _decode(client.get_blob(metadata.ref, entry.sha))
    return KeyFile(
        path=entry.path, size=size, content=content, truncated=truncated, skipped=skipped
    )


def read_repository(
    client: GitHubClient, metadata: RepoMetadata, revision: str | None = None
) -> RepoSnapshot:
    """Načte strom a obsah klíčových souborů.

    revision je SHA commitu nebo název větve (výchozí: výchozí větev repozitáře).
    Projekt se načítá podle SHA commitu, aby struktura přesně odpovídala uloženému commitu.
    """
    tree = client.get_tree(metadata.ref, revision or metadata.default_branch)
    file_tree, cut_by_limit = build_file_tree(tree.entries)
    key_files = [
        asdict(read_key_file(client, metadata, entry)) for entry in select_key_files(tree.entries)
    ]
    return RepoSnapshot(
        file_tree=file_tree,
        key_files=key_files,
        tree_truncated=tree.truncated or cut_by_limit,
    )
