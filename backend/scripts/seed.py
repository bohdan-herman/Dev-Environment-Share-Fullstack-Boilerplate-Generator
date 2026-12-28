"""Naplní databázi ukázkovými daty pro vývoj a předvedení aplikace.

Vytvoří testovacího uživatele a několik ukázkových projektů, dva i s hotovou AI analýzou.
Projekty jsou z falešného GitHubu (github_fake.py) a analýzy od falešné AI (ai/fake.py) –
skript funguje bez internetu i bez klíče a nic nestojí.
Spustit ho lze opakovaně; co už existuje, se znovu nevytváří.

Použití (ze složky backend):
    python scripts/seed.py

Přihlášení do aplikace: demo@example.cz / Demo1234
"""

import sys
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app.models  # noqa: E402, F401 – registrace všech modelů
from app.core.config import get_settings  # noqa: E402
from app.core.database import SessionLocal  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.modules.ai.fake import FAKE_MODEL  # noqa: E402
from app.modules.ai.models import Analysis  # noqa: E402
from app.modules.ai.prompts import PROMPT_VERSION  # noqa: E402
from app.modules.ai.service import run_analysis  # noqa: E402
from app.modules.projects import service as projects_service  # noqa: E402
from app.modules.projects.github_fake import FakeGitHubClient  # noqa: E402
from app.modules.projects.models import Project  # noqa: E402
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
# Poslední projekt zůstává bez analýzy, aby šlo předvést i její spuštění.
ANALYSED_REPOSITORIES = DEMO_REPOSITORIES[:2]


def analyse(db: Session, project: Project) -> None:
    """Uloží projektu výsledek falešné AI – stejnou cestou jako skutečná analýza."""
    analysis = Analysis(
        project_id=project.id,
        user_id=project.owner_id,
        commit_sha=project.commit_sha,
        model=FAKE_MODEL,
        prompt_version=PROMPT_VERSION,
    )
    db.add(analysis)
    db.flush()
    analysis_id = analysis.id
    db.commit()

    settings = get_settings()
    original = settings.ai_fake
    settings.ai_fake = True
    try:
        run_analysis(analysis_id, sessionmaker(db.get_bind()))
    finally:
        settings.ai_fake = original
    db.refresh(analysis)
    if analysis.status != "succeeded":
        raise RuntimeError(f"Ukázková analýza se nepovedla: {analysis.error_code}")


def seed(db: Session) -> dict[str, int]:
    """Vytvoří ukázková data. Vrací počet nově vytvořených uživatelů, projektů a analýz."""
    created = {"users": 0, "projects": 0, "analyses": 0}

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

    for repo_url in ANALYSED_REPOSITORIES:
        project = projects_service.find_by_repo_url(db, user, repo_url)
        # Projekt, který už někdo analyzoval, zůstane beze změny.
        if project and not db.scalar(
            select(Analysis.id).where(Analysis.project_id == project.id).limit(1)
        ):
            analyse(db, project)
            created["analyses"] += 1

    return created


def main() -> None:
    if get_settings().environment == "production":
        sys.exit("Ukázková data se do produkční databáze nenahrávají.")

    with SessionLocal() as db:
        created = seed(db)

    print(
        f"Vytvořeno: {created['users']} uživatelů, {created['projects']} projektů, "
        f"{created['analyses']} analýz."
    )
    print(f"Přihlášení: {DEMO_EMAIL} / {DEMO_PASSWORD}")


if __name__ == "__main__":
    main()
