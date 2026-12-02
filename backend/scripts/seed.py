"""Naplní databázi ukázkovými daty pro vývoj a předvedení aplikace.

Vytvoří testovacího uživatele a několik ukázkových projektů. Projekty se nenačítají
z GitHubu, ale z falešného GitHubu (github_fake.py) – skript funguje i bez internetu.
Spustit ho lze opakovaně; co už existuje, se znovu nevytváří.

Použití (ze složky backend):
    python scripts/seed.py

Přihlášení do aplikace: demo@example.cz / Demo1234
"""

import sys
from pathlib import Path

from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app.models  # noqa: E402, F401 – registrace všech modelů
from app.core.config import get_settings  # noqa: E402
from app.core.database import SessionLocal  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.modules.projects import service as projects_service  # noqa: E402
from app.modules.projects.github_fake import FakeGitHubClient  # noqa: E402
from app.modules.users import service as users_service  # noqa: E402
from app.modules.users.models import User  # noqa: E402

DEMO_EMAIL = "demo@example.cz"
DEMO_USERNAME = "demo"
DEMO_PASSWORD = "Demo1234"

DEMO_REPOSITORIES = [
    "https://github.com/demo/fastapi-todo",
    "https://github.com/demo/react-portfolio",
    "https://github.com/demo/node-chat",
]


def seed(db: Session) -> dict[str, int]:
    """Vytvoří ukázková data. Vrací počet nově vytvořených uživatelů a projektů."""
    created = {"users": 0, "projects": 0}

    user = users_service.get_by_email(db, DEMO_EMAIL)
    if user is None:
        user = User(
            email=DEMO_EMAIL,
            username=DEMO_USERNAME,
            password_hash=hash_password(DEMO_PASSWORD),
        )
        db.add(user)
        db.commit()
        created["users"] += 1

    github = FakeGitHubClient()
    for repo_url in DEMO_REPOSITORIES:
        if projects_service.find_by_repo_url(db, user, repo_url) is None:
            projects_service.create_project(db, github, user, repo_url)  # type: ignore[arg-type]
            created["projects"] += 1

    return created


def main() -> None:
    if get_settings().environment == "production":
        sys.exit("Ukázková data se do produkční databáze nenahrávají.")

    with SessionLocal() as db:
        created = seed(db)

    print(f"Vytvořeno: {created['users']} uživatelů, {created['projects']} projektů.")
    print(f"Přihlášení: {DEMO_EMAIL} / {DEMO_PASSWORD}")


if __name__ == "__main__":
    main()
