"""Testy databázových modelů User a Project a omezení v databázi."""

import uuid

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Project, User


def make_user(email: str = "jan@example.cz", username: str = "jan") -> User:
    return User(email=email, username=username, password_hash="hash")


def make_project(owner: str = "fastapi", name: str = "fastapi", **fields) -> Project:
    return Project(
        repo_url=f"https://github.com/{owner}/{name}",
        repo_owner=owner,
        repo_name=name,
        default_branch="main",
        **fields,
    )


def test_user_is_created_with_defaults(db_session: Session) -> None:
    user = make_user()
    db_session.add(user)
    db_session.flush()
    db_session.refresh(user)

    assert isinstance(user.id, uuid.UUID)
    assert user.is_active is True
    assert user.created_at is not None
    assert user.updated_at is not None


@pytest.mark.parametrize(
    ("first", "second"),
    [
        (
            {"email": "jan@example.cz", "username": "jan"},
            {"email": "jan@example.cz", "username": "petr"},
        ),
        (
            {"email": "jan@example.cz", "username": "jan"},
            {"email": "Jan@Example.CZ", "username": "petr"},
        ),
        (
            {"email": "jan@example.cz", "username": "jan"},
            {"email": "petr@example.cz", "username": "jan"},
        ),
        (
            {"email": "jan@example.cz", "username": "jan"},
            {"email": "petr@example.cz", "username": "JAN"},
        ),
    ],
    ids=["stejny-email", "email-jina-velikost", "stejne-jmeno", "jmeno-jina-velikost"],
)
def test_email_and_username_are_unique_case_insensitive(
    db_session: Session, first: dict[str, str], second: dict[str, str]
) -> None:
    db_session.add(make_user(**first))
    db_session.flush()

    db_session.add(make_user(**second))
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_different_users_can_be_created(db_session: Session) -> None:
    db_session.add_all([make_user(), make_user("petr@example.cz", "petr")])
    db_session.flush()

    assert db_session.scalar(select(text("count(*)")).select_from(User)) == 2


def test_project_belongs_to_user(db_session: Session) -> None:
    user = make_user()
    user.projects.append(make_project())
    db_session.add(user)
    db_session.flush()

    project = db_session.scalars(select(Project)).one()
    assert project.owner_id == user.id
    assert project.owner is user
    assert project.created_at is not None


def test_project_without_existing_user_is_rejected(db_session: Session) -> None:
    db_session.add(make_project(owner_id=uuid.uuid4()))

    with pytest.raises(IntegrityError):
        db_session.flush()


def test_deleting_user_deletes_projects_in_database(db_session: Session) -> None:
    user = make_user()
    user.projects.append(make_project())
    db_session.add(user)
    db_session.flush()

    # Mazání přímo v SQL ověřuje ON DELETE CASCADE v databázi, ne jen v ORM.
    db_session.execute(text("DELETE FROM users WHERE id = :id"), {"id": user.id})
    db_session.expunge_all()

    assert db_session.scalar(text("SELECT count(*) FROM projects")) == 0
