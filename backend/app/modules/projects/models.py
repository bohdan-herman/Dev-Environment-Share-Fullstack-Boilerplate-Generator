"""Databázový model projektu."""

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.models import CreatedAtMixin, UuidPrimaryKeyMixin

if TYPE_CHECKING:
    from app.modules.users.models import User


class Project(UuidPrimaryKeyMixin, CreatedAtMixin, Base):
    """Projekt přidaný odkazem na veřejný repozitář."""

    __tablename__ = "projects"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    repo_url: Mapped[str] = mapped_column(String(500), nullable=False)

    owner: Mapped["User"] = relationship(back_populates="projects")

    def __repr__(self) -> str:
        return f"<Project {self.repo_url}>"
