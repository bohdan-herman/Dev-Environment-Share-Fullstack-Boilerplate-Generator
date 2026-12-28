"""Databázový model konfigurace projektu."""

import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import Boolean, ForeignKey, String, Text, Uuid, false, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.models import TimestampMixin, UuidPrimaryKeyMixin

if TYPE_CHECKING:
    from app.modules.ai.models import Analysis


class ProjectConfig(UuidPrimaryKeyMixin, TimestampMixin, Base):
    """Aktuální popis a soubory ke spuštění projektu, včetně ručních úprav autora."""

    __tablename__ = "project_configs"

    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    # Analýza, ze které konfigurace vznikla. Její výsledek se ruční úpravou nemění.
    analysis_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("analyses.id", ondelete="SET NULL"), index=True
    )
    # Commit, pro který konfigurace platí.
    commit_sha: Mapped[str | None] = mapped_column(String(40))

    description: Mapped[str] = mapped_column(Text, nullable=False)
    # [{"path": "docker-compose.yml", "content": "…"}], prázdné = projekt nejde spustit.
    files: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    is_edited: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )

    analysis: Mapped["Analysis | None"] = relationship()

    def __repr__(self) -> str:
        return f"<ProjectConfig {self.project_id}>"
