"""Prostředí Alembicu – připojení k databázi a metadata modelů pro migrace."""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

import app.models  # noqa: F401 – registrace všech modelů v Base.metadata
from app.core.config import get_settings
from app.core.database import Base

config = context.config

if config.config_file_name is not None:
    # Nevypínat loggery aplikace, když se migrace spouští uvnitř procesu (např. v testech).
    fileConfig(config.config_file_name, disable_existing_loggers=False)

# Metadata všech modelů – podle nich Alembic generuje migrace (autogenerate).
target_metadata = Base.metadata


def get_url() -> str:
    """Adresa databáze: přednost má hodnota nastavená v Configu (např. v testech),
    jinak se použije DATABASE_URL z konfigurace aplikace."""
    return config.get_main_option("sqlalchemy.url") or get_settings().database_url


def run_migrations_offline() -> None:
    """Vygeneruje SQL skript bez připojení k databázi."""
    context.configure(
        url=get_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Provede migrace přímo v databázi."""
    connectable = create_engine(get_url(), poolclass=pool.NullPool)

    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
