"""Registr všech databázových modelů.

Import tohoto modulu zaregistruje všechny tabulky v Base.metadata – používá ho
Alembic (autogenerate) a testy. Každý nový model je potřeba přidat sem.
"""

from app.modules.ai.models import Analysis
from app.modules.auth.models import RefreshToken
from app.modules.oauth.models import OAuthAccount
from app.modules.project_config.models import ProjectConfig
from app.modules.projects.models import Project
from app.modules.users.models import User

__all__ = ["Analysis", "OAuthAccount", "Project", "ProjectConfig", "RefreshToken", "User"]
