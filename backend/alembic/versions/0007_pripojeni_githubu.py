"""Připojení GitHubu

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-03 12:10:00.000000

K propojenému účtu GitHubu se ukládá zašifrovaný přístupový token, aby šly požadavky
na GitHub z limitu uživatele (5000 za hodinu) a šlo vypsat jeho repozitáře.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Přidá sloupce pro token."""
    op.add_column("oauth_accounts", sa.Column("access_token_encrypted", sa.Text(), nullable=True))
    op.add_column("oauth_accounts", sa.Column("token_scope", sa.String(length=255), nullable=True))
    op.add_column(
        "oauth_accounts", sa.Column("token_updated_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    """Odstraní uložené tokeny."""
    for column in ("token_updated_at", "token_scope", "access_token_encrypted"):
        op.drop_column("oauth_accounts", column)
