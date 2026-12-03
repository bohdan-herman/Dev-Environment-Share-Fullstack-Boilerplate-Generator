"""Databázový model projektu."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    false,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.engine.default import DefaultExecutionContext
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.models import TimestampMixin, UuidPrimaryKeyMixin

if TYPE_CHECKING:
    from app.modules.users.models import User


def _default_branch(context: DefaultExecutionContext) -> str:
    """Sledovaná větev, pokud není zadaná: výchozí větev repozitáře."""
    return context.get_current_parameters()["default_branch"]


# draft = rozpracovaný (vidí ho jen autor), published = zveřejněný ve feedu (výstup 3).
PROJECT_STATUSES = ("draft", "published")


class Project(UuidPrimaryKeyMixin, TimestampMixin, Base):
    """Projekt přidaný odkazem na veřejný repozitář."""

    __tablename__ = "projects"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )

    # --- Repozitář ---
    repo_url: Mapped[str] = mapped_column(String(500), nullable=False)
    repo_owner: Mapped[str] = mapped_column(String(100), nullable=False)
    repo_name: Mapped[str] = mapped_column(String(100), nullable=False)
    default_branch: Mapped[str] = mapped_column(String(255), nullable=False)

    # --- Sledovaná verze kódu: větev a její commit, ze kterého je načtená struktura ---
    branch: Mapped[str] = mapped_column(String(255), nullable=False, default=_default_branch)
    commit_sha: Mapped[str | None] = mapped_column(String(40))
    commit_message: Mapped[str | None] = mapped_column(String(500))
    commit_author: Mapped[str | None] = mapped_column(String(255))
    commit_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Kdy se data naposledy načetla z GitHubu.
    synced_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    # Proč selhala poslední automatická aktualizace (např. repozitář byl smazán).
    sync_error: Mapped[str | None] = mapped_column(String(255))

    # --- Metadata z GitHubu ---
    description: Mapped[str | None] = mapped_column(Text)
    primary_language: Mapped[str | None] = mapped_column(String(100))
    license_spdx: Mapped[str | None] = mapped_column(String(100))
    stars: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")

    # --- Struktura a klíčové soubory (vstup pro AI ve výstupu 2) ---
    file_tree: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    key_files: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    tree_truncated: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )

    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="draft", server_default="draft"
    )

    owner: Mapped["User"] = relationship(back_populates="projects")

    __table_args__ = (
        CheckConstraint(f"status IN {PROJECT_STATUSES}", name="status"),
        CheckConstraint("stars >= 0", name="stars_non_negative"),
    )

    @property
    def full_name(self) -> str:
        return f"{self.repo_owner}/{self.repo_name}"

    def __repr__(self) -> str:
        return f"<Project {self.full_name}>"


# Jeden uživatel nemůže přidat stejný repozitář dvakrát (bez ohledu na velikost písmen).
Index("uq_projects_owner_repo_url", Project.owner_id, func.lower(Project.repo_url), unique=True)
