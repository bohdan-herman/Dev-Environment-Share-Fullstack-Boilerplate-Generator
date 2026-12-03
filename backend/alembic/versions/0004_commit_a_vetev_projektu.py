"""Commit a větev projektu

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-03 10:55:00.000000

Projekt si pamatuje sledovanou větev a commit, ze kterého je načtená jeho struktura
(SHA, zpráva, autor, datum), a kdy se naposledy načetl z GitHubu. Existující projekty
sledují svou výchozí větev; commit u nich zatím není známý (doplní se aktualizací).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Přidá sloupce větve, commitu a času poslední aktualizace."""
    op.add_column("projects", sa.Column("branch", sa.String(length=255), nullable=True))
    op.execute("UPDATE projects SET branch = default_branch")
    op.alter_column("projects", "branch", nullable=False)

    op.add_column("projects", sa.Column("commit_sha", sa.String(length=40), nullable=True))
    op.add_column("projects", sa.Column("commit_message", sa.String(length=500), nullable=True))
    op.add_column("projects", sa.Column("commit_author", sa.String(length=255), nullable=True))
    op.add_column(
        "projects", sa.Column("commit_date", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "projects",
        sa.Column(
            "synced_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
    )
    # Existující projekty se naposledy načetly při přidání.
    op.execute("UPDATE projects SET synced_at = created_at")


def downgrade() -> None:
    """Odstraní sloupce větve a commitu."""
    for column in (
        "synced_at",
        "commit_date",
        "commit_author",
        "commit_message",
        "commit_sha",
        "branch",
    ):
        op.drop_column("projects", column)
