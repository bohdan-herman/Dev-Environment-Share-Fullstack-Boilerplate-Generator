"""Seznam routerů všech modulů. Nový modul se do aplikace zapojí přidáním sem."""

from fastapi import APIRouter

from app.modules.ai.router import analyses_router
from app.modules.ai.router import router as ai_router
from app.modules.auth.router import router as auth_router
from app.modules.github_account.router import router as github_router
from app.modules.health.router import router as health_router
from app.modules.oauth.router import router as oauth_router
from app.modules.project_config.router import router as config_router
from app.modules.projects.router import router as projects_router
from app.modules.runner.router import router as runner_router
from app.modules.users.router import router as users_router

MODULE_ROUTERS: list[APIRouter] = [
    health_router,
    auth_router,
    oauth_router,
    users_router,
    projects_router,
    github_router,
    ai_router,
    analyses_router,
    config_router,
    runner_router,
]


def build_api_router() -> APIRouter:
    """Spojí routery všech modulů do jednoho routeru API."""
    api_router = APIRouter()
    for router in MODULE_ROUTERS:
        api_router.include_router(router)
    return api_router
