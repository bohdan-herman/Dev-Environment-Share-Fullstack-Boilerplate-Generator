"""Vytvoří databázi z DATABASE_URL, pokud ještě neexistuje.

Použití (např. pro end-to-end testy s vlastní databází):
    DATABASE_URL=postgresql+psycopg://devshare:devshare@localhost:5432/devshare_e2e \\
        python scripts/ensure_database.py
"""

import sys
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings  # noqa: E402


def main() -> None:
    url = make_url(get_settings().database_url)
    name = url.database
    # Připojení k systémové databázi "postgres", ze které lze vytvářet další.
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        exists = conn.scalar(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": name})
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{name}"'))
            print(f"Databáze {name} vytvořena.")
        else:
            print(f"Databáze {name} už existuje.")
    admin.dispose()


if __name__ == "__main__":
    main()
