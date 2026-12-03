"""Databázový model propojení uživatele s účtem u poskytovatele OAuth (GitHub, Google)."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.models import CreatedAtMixin, UuidPrimaryKeyMixin

if TYPE_CHECKING:
    from app.modules.users.models import User

OAUTH_PROVIDERS = ("github", "google")


class OAuthAccount(UuidPrimaryKeyMixin, CreatedAtMixin, Base):
    """Účet u poskytovatele, kterým se uživatel přihlašuje. Jeden uživatel jich může mít víc."""

    __tablename__ = "oauth_accounts"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    provider: Mapped[str] = mapped_column(String(20), nullable=False)
    # Stálé ID účtu u poskytovatele (e-mail i přezdívka se mohou změnit).
    provider_user_id: Mapped[str] = mapped_column(String(255), nullable=False)
    # E-mail a přezdívka u poskytovatele při posledním přihlášení (jen pro informaci).
    email: Mapped[str | None] = mapped_column(String(255))
    login: Mapped[str | None] = mapped_column(String(255))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Připojený GitHub: přístupový token (zašifrovaný), jeho oprávnění a kdy byl uložen.
    # S tokenem jdou požadavky na GitHub z limitu uživatele (5000/h) místo sdíleného limitu.
    access_token_encrypted: Mapped[str | None] = mapped_column(Text)
    token_scope: Mapped[str | None] = mapped_column(String(255))
    token_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped["User"] = relationship()

    __table_args__ = (
        UniqueConstraint("provider", "provider_user_id"),
        CheckConstraint(f"provider IN {OAUTH_PROVIDERS}", name="provider"),
    )

    def __repr__(self) -> str:
        return f"<OAuthAccount {self.provider}:{self.provider_user_id}>"
