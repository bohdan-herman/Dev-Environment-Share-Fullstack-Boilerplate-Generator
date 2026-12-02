"""Modul health – kontrola, že server a databáze běží."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import ServiceUnavailableError

router = APIRouter(prefix="/health", tags=["health"])


@router.get("")
def health() -> dict[str, str]:
    """Ověření, že server běží."""
    return {"status": "ok"}


@router.get("/db")
def health_db(db: Annotated[Session, Depends(get_db)]) -> dict[str, str]:
    """Ověření, že server dosáhne na databázi."""
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise ServiceUnavailableError(
            "Databáze je nedostupná.", code="database_unavailable"
        ) from exc
    return {"status": "ok", "database": "ok"}
