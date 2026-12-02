"""Databázový model refresh tokenu."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.models import CreatedAtMixin, UuidPrimaryKeyMixin


class RefreshToken(UuidPrimaryKeyMixin, CreatedAtMixin, Base):
    """Dlouhodobý token pro obnovení přihlášení.

    V databázi je jen SHA-256 hash tokenu – při úniku databáze nejdou tokeny zneužít.
    Při každém obnovení se token vymění za nový (rotace); starý se zneplatní
    a odkáže na svého nástupce (replaced_by_id).
    """

    __tablename__ = "refresh_tokens"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    replaced_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("refresh_tokens.id", ondelete="SET NULL")
    )

    def __repr__(self) -> str:
        return f"<RefreshToken user={self.user_id} revoked={self.revoked_at is not None}>"
