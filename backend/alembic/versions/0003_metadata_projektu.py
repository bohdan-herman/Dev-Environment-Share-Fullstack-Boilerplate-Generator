"""Metadata projektu

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-21 17:08:52.604117

Rozšíří tabulku projects o metadata repozitáře z GitHubu, strukturu souborů,
klíčové soubory a stav projektu. Existující projekty (měly jen repo_url)
dostanou vlastníka a název repozitáře dopočítané z odkazu.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Přidá sloupce s metadaty, omezení a unikátní index."""
    # Povinné sloupce nejdřív jako nepovinné, aby šly doplnit u existujících řádků.
    op.add_column("projects", sa.Column("repo_owner", sa.String(length=100), nullable=True))
    op.add_column("projects", sa.Column("repo_name", sa.String(length=100), nullable=True))
    op.add_column("projects", sa.Column("default_branch", sa.String(length=255), nullable=True))

    # https://github.com/vlastnik/repozitar → části 4 a 5 po rozdělení podle "/".
    op.execute(
        """
        UPDATE projects
        SET repo_owner = split_part(repo_url, '/', 4),
            repo_name = split_part(repo_url, '/', 5),
            default_branch = 'main'
        """
    )
    op.alter_column("projects", "repo_owner", nullable=False)
    op.alter_column("projects", "repo_name", nullable=False)
    op.alter_column("projects", "default_branch", nullable=False)

    op.add_column("projects", sa.Column("description", sa.Text(), nullable=True))
    op.add_column("projects", sa.Column("primary_language", sa.String(length=100), nullable=True))
    op.add_column("projects", sa.Column("license_spdx", sa.String(length=100), nullable=True))
    op.add_column(
        "projects", sa.Column("stars", sa.Integer(), server_default="0", nullable=False)
    )
    op.add_column(
        "projects",
        sa.Column(
            "file_tree",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )
    op.add_column(
        "projects",
        sa.Column(
            "key_files",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )
    op.add_column(
        "projects",
        sa.Column("tree_truncated", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.add_column(
        "projects",
        sa.Column("status", sa.String(length=20), server_default="draft", nullable=False),
    )
    op.add_column(
        "projects",
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
    )

    op.create_check_constraint(
        op.f("ck_projects_status"), "projects", "status IN ('draft', 'published')"
    )
    op.create_check_constraint(op.f("ck_projects_stars_non_negative"), "projects", "stars >= 0")
    op.create_index(
        "uq_projects_owner_repo_url",
        "projects",
        ["owner_id", sa.literal_column("lower(repo_url)")],
        unique=True,
    )


def downgrade() -> None:
    """Odstraní sloupce s metadaty (data v nich se ztratí)."""
    op.drop_index("uq_projects_owner_repo_url", table_name="projects")
    op.drop_constraint(op.f("ck_projects_stars_non_negative"), "projects", type_="check")
    op.drop_constraint(op.f("ck_projects_status"), "projects", type_="check")
    for column in (
        "updated_at",
        "status",
        "tree_truncated",
        "key_files",
        "file_tree",
        "stars",
        "license_spdx",
        "primary_language",
        "description",
        "default_branch",
        "repo_name",
        "repo_owner",
    ):
        op.drop_column("projects", column)
