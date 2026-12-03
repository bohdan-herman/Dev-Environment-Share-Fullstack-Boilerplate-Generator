"""Databázový model uživatele."""

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, Index, String, func, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.models import TimestampMixin, UuidPrimaryKeyMixin

if TYPE_CHECKING:
    from app.modules.projects.models import Project


class User(UuidPrimaryKeyMixin, TimestampMixin, Base):
    """Uživatelský účet."""

    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(255), nullable=False)
    username: Mapped[str] = mapped_column(String(50), nullable=False)
    # None = účet bez hesla, přihlašuje se jen přes GitHub/Google (OAuth).
    password_hash: Mapped[str | None] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )

    projects: Mapped[list["Project"]] = relationship(
        back_populates="owner", cascade="all, delete-orphan", passive_deletes=True
    )

    def __repr__(self) -> str:
        return f"<User {self.username}>"


# Unikátnost bez ohledu na velikost písmen (Jan@Example.cz = jan@example.cz).
Index("uq_users_email_lower", func.lower(User.email), unique=True)
Index("uq_users_username_lower", func.lower(User.username), unique=True)
