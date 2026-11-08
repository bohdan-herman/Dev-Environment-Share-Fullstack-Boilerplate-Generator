"""Testy připojení k databázi, testovací izolace a migrací."""

from collections.abc import Iterator

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.database import Base, get_db
from app.main import create_app
from tests.conftest import alembic_config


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
    assert response.json()["error"]["code"] == "database_unavailable"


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


def _tables(database_url: str) -> set[str]:
    engine = create_engine(database_url)
    try:
        return set(inspect(engine).get_table_names()) - {"alembic_version"}
    finally:
        engine.dispose()


def test_alembic_upgrade_and_downgrade_on_empty_database(empty_database: str) -> None:
    config = alembic_config(empty_database)

    command.upgrade(config, "head")
    assert {"users", "projects"} <= _tables(empty_database)

    command.downgrade(config, "base")
    assert _tables(empty_database) == set()

    # Migrace musí jít aplikovat znovu i po vrácení.
    command.upgrade(config, "head")
    assert {"users", "projects"} <= _tables(empty_database)


def test_models_match_migrations(db_engine: Engine, test_database_url: str) -> None:
    """Modely a migrace jsou v souladu – v modelech není změna bez migrace."""
    command.check(alembic_config(test_database_url))
