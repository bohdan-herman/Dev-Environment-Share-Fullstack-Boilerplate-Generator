"""Práce s uživatelskými účty v databázi."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.users.models import User


def get_by_email(db: Session, email: str) -> User | None:
    """Najde uživatele podle e-mailu bez ohledu na velikost písmen."""
    return db.scalar(select(User).where(func.lower(User.email) == email.lower()))


def get_by_username(db: Session, username: str) -> User | None:
    """Najde uživatele podle jména bez ohledu na velikost písmen."""
    return db.scalar(select(User).where(func.lower(User.username) == username.lower()))
