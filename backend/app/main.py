"""Vstupní bod backendu – vytvoření FastAPI aplikace."""

from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db

health_router = APIRouter(tags=["health"])


@health_router.get("/health")
def health() -> dict[str, str]:
    """Ověření, že server běží."""
    return {"status": "ok"}


@health_router.get("/health/db")
def health_db(db: Annotated[Session, Depends(get_db)]) -> JSONResponse:
    """Ověření, že server dosáhne na databázi."""
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        return JSONResponse(status_code=503, content={"status": "error", "database": "nedostupná"})
    return JSONResponse(content={"status": "ok", "database": "ok"})


def create_app(settings: Settings | None = None) -> FastAPI:
    """Vytvoří a nakonfiguruje instanci aplikace."""
    settings = settings or get_settings()

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        debug=settings.debug,
        docs_url=f"{settings.api_prefix}/docs",
        openapi_url=f"{settings.api_prefix}/openapi.json",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health_router, prefix=settings.api_prefix)
    return app


app = create_app()
