"""Vstupní bod backendu – vytvoření FastAPI aplikace."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import app.models  # noqa: F401 – registrace všech databázových modelů (vztahy mezi nimi)
from app.api import build_api_router
from app.core.config import Settings, get_settings
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging, register_request_logging


def create_app(settings: Settings | None = None) -> FastAPI:
    """Vytvoří a nakonfiguruje instanci aplikace."""
    settings = settings or get_settings()
    configure_logging(settings.debug)

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        debug=settings.debug,
        docs_url=f"{settings.api_prefix}/docs",
        openapi_url=f"{settings.api_prefix}/openapi.json",
    )

    register_request_logging(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_error_handlers(app)

    app.include_router(build_api_router(), prefix=settings.api_prefix)
    return app


app = create_app()
