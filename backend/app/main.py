"""Vstupní bod backendu – vytvoření FastAPI aplikace."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import app.models  # noqa: F401 – registrace všech databázových modelů (vztahy mezi nimi)
from app.api import build_api_router
from app.core.config import Settings, get_settings
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging, register_request_logging
from app.modules.ai.service import recover_interrupted_analyses
from app.modules.projects import auto_sync


def build_lifespan(settings: Settings):
    """Při startu uklidí přerušené analýzy a spustí plánovač, při vypnutí ho zastaví."""

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        task = None
        if settings.environment != "test":
            from app.core.database import SessionLocal

            await asyncio.to_thread(recover_interrupted_analyses, SessionLocal)
        if settings.auto_sync_active:
            from app.core.database import engine

            task = asyncio.create_task(auto_sync.auto_sync_loop(settings, engine))
        yield
        if task is not None:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    return lifespan


def create_app(settings: Settings | None = None) -> FastAPI:
    """Vytvoří a nakonfiguruje instanci aplikace."""
    settings = settings or get_settings()
    configure_logging(settings.debug)

    app = FastAPI(
        title=settings.app_name,
        version="0.2.0",
        debug=settings.debug,
        docs_url=f"{settings.api_prefix}/docs",
        openapi_url=f"{settings.api_prefix}/openapi.json",
        lifespan=build_lifespan(settings),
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
