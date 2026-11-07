"""Testy připojení k databázi, testovací izolace a migrací."""

from collections.abc import Iterator

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.config import BACKEND_DIR, Settings
from app.core.database import Base, get_db
from app.main import create_app


def test_session_uses_test_database(db_session: Session) -> None:
    database = db_session.execute(text("SELECT current_database()")).scalar_one()

    assert database.endswith("_test")


def test_health_db_returns_ok(client: TestClient) -> None:
    response = client.get("/api/health/db")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_health_db_returns_503_when_database_is_unavailable(settings: Settings) -> None:
    # Port 1 je vždy zavřený – připojení okamžitě selže.
    broken_engine = create_engine("postgresql+psycopg://x:x@127.0.0.1:1/x")

    def broken_db() -> Iterator[Session]:
        with Session(broken_engine) as session:
            yield session

    app = create_app(settings)
    app.dependency_overrides[get_db] = broken_db

    response = TestClient(app).get("/api/health/db")

    assert response.status_code == 503
    assert response.json()["status"] == "error"


def test_changes_are_rolled_back_after_test(db_session: Session, db_engine: Engine) -> None:
    db_session.execute(text("CREATE TABLE kontrola_rollbacku (id int)"))
    db_session.commit()

    # Jiné připojení tabulku nevidí – změny testu se do databáze nikdy nepotvrdí.
    with db_engine.connect() as other:
        exists = other.execute(text("SELECT to_regclass('kontrola_rollbacku')")).scalar()

    assert exists is None


def test_naming_convention_is_set() -> None:
    assert Base.metadata.naming_convention["pk"] == "pk_%(table_name)s"


@pytest.fixture
def empty_database(db_engine: Engine, test_database_url: str) -> Iterator[str]:
    """Dočasná prázdná databáze pro ověření migrací, po testu se smaže."""
    url = make_url(test_database_url)
    name = f"{url.database}_migrace"
    admin = create_engine(url, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{name}"'))
        conn.execute(text(f'CREATE DATABASE "{name}"'))
    try:
        yield url.set(database=name).render_as_string(hide_password=False)
    finally:
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()


def test_alembic_upgrade_and_downgrade_on_empty_database(empty_database: str) -> None:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", empty_database)

    command.upgrade(config, "head")
    command.downgrade(config, "base")
