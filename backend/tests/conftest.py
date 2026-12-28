"""Sdílené fixtures pro testy backendu.

Testy, které potřebují databázi, používají samostatnou testovací databázi
(TEST_DATABASE_URL, výchozí devshare_test). Každý test běží v transakci,
která se po jeho skončení vrátí zpět, takže testy se navzájem neovlivňují.
"""

from collections.abc import Iterator

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.config import BACKEND_DIR, Settings, get_settings
from app.core.database import get_db
from app.main import create_app


@pytest.fixture(autouse=True)
def fast_password_hashing(monkeypatch: pytest.MonkeyPatch) -> None:
    """V testech stačí nejnižší náročnost bcrypt – hashování je pak rychlé."""
    monkeypatch.setattr(get_settings(), "bcrypt_rounds", 4)


@pytest.fixture(autouse=True)
def no_real_ai(monkeypatch: pytest.MonkeyPatch) -> None:
    """Testy nikdy nepoužijí skutečný klíč ke Claude API z prostředí ani z .env."""
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(get_settings(), "anthropic_api_key", None)
    monkeypatch.setattr(get_settings(), "ai_fake", False)
    # Start aplikace v testu nesmí sahat na analýzy ve vývojové databázi.
    monkeypatch.setattr("app.main.recover_interrupted_analyses", lambda _: None)


@pytest.fixture
def settings() -> Settings:
    """Testovací nastavení nezávislé na lokálním souboru .env."""
    return Settings(_env_file=None, environment="test")


@pytest.fixture(scope="session")
def test_database_url() -> str:
    """Adresa testovací databáze (z proměnné TEST_DATABASE_URL nebo .env)."""
    return get_settings().test_database_url


def alembic_config(database_url: str) -> Config:
    """Konfigurace Alembicu namířená na zadanou databázi."""
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", database_url)
    return config


@pytest.fixture(scope="session")
def db_engine(test_database_url: str) -> Iterator[Engine]:
    """Jeden engine pro celou testovací session; databáze se nejdřív zmigruje na head."""
    command.upgrade(alembic_config(test_database_url), "head")
    engine = create_engine(test_database_url)
    yield engine
    engine.dispose()


@pytest.fixture
def db_session(db_engine: Engine) -> Iterator[Session]:
    """Session uvnitř transakce, která se po testu vrátí (rollback).

    I volání session.commit() v testu potvrdí jen savepoint, takže data
    po testu v databázi nezůstanou.
    """
    connection = db_engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def client(settings: Settings, db_session: Session) -> Iterator[TestClient]:
    """HTTP klient pro volání API, napojený na testovací databázi."""
    app = create_app(settings)
    app.dependency_overrides[get_db] = lambda: db_session
    with TestClient(app) as test_client:
        yield test_client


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
