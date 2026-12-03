"""Chyba automatické aktualizace

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-03 11:20:00.000000

Projekt si pamatuje, proč selhala poslední automatická aktualizace z GitHubu
(např. repozitář byl smazán nebo přestal být veřejný). Úspěšná aktualizace chybu smaže.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Přidá sloupec sync_error."""
    op.add_column("projects", sa.Column("sync_error", sa.String(length=255), nullable=True))


def downgrade() -> None:
    """Odstraní sloupec sync_error."""
    op.drop_column("projects", "sync_error")
