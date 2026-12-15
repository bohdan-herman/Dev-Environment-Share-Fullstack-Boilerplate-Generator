"""Databázový model AI analýzy."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.models import CreatedAtMixin, UuidPrimaryKeyMixin
from app.modules.ai.analysis_errors import AnalysisFailure

if TYPE_CHECKING:
    from app.modules.projects.models import Project

# pending = čeká, running = probíhá, succeeded = hotovo, failed = nepovedlo se.
ACTIVE_STATUSES = ("pending", "running")
FINISHED_STATUSES = ("succeeded", "failed")
ANALYSIS_STATUSES = ACTIVE_STATUSES + FINISHED_STATUSES


class Analysis(UuidPrimaryKeyMixin, CreatedAtMixin, Base):
    """Jeden běh AI analýzy projektu. Záznamy se zároveň počítají do měsíčního limitu."""

    __tablename__ = "analyses"

    # None = projekt byl smazán. Záznam zůstává, jinak by šlo limit obejít smazáním projektu.
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("projects.id", ondelete="SET NULL"), index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="pending", server_default="pending"
    )
    # Commit, ze kterého analýza vznikla (prázdný repozitář ho nemá).
    commit_sha: Mapped[str | None] = mapped_column(String(40))
    model: Mapped[str] = mapped_column(String(100), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(20), nullable=False)

    # none_as_null: None se uloží jako prázdná hodnota, ne jako JSON null.
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    # Kód chyby v jednotném formátu, např. ai_timeout.
    error_code: Mapped[str | None] = mapped_column(String(50))
    input_tokens: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    output_tokens: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )

    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    project: Mapped["Project | None"] = relationship()

    __table_args__ = (
        CheckConstraint(f"status IN {ANALYSIS_STATUSES}", name="status"),
        CheckConstraint("(status = 'succeeded') = (result IS NOT NULL)", name="result"),
        CheckConstraint("(status = 'failed') = (error_code IS NOT NULL)", name="error_code"),
        CheckConstraint(
            f"(status IN {FINISHED_STATUSES}) = (finished_at IS NOT NULL)", name="finished_at"
        ),
        CheckConstraint("input_tokens >= 0 AND output_tokens >= 0", name="tokens_non_negative"),
        # Nejvýše jedna běžící analýza na projekt – platí i pro souběžné požadavky.
        Index(
            "uq_analyses_active_project",
            "project_id",
            unique=True,
            postgresql_where=text(f"status IN {ACTIVE_STATUSES}"),
        ),
        # Počítání analýz uživatele za měsíc.
        Index("ix_analyses_user_id_created_at", "user_id", "created_at"),
    )

    @property
    def is_active(self) -> bool:
        return self.status in ACTIVE_STATUSES

    @property
    def error(self) -> AnalysisFailure | None:
        """Důvod neúspěchu včetně zprávy pro uživatele."""
        return AnalysisFailure.from_code(self.error_code) if self.error_code else None

    def __repr__(self) -> str:
        return f"<Analysis {self.id} {self.status}>"
