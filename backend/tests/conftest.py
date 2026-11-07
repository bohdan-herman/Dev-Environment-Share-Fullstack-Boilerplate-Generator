"""Sdílené fixtures pro testy backendu."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def settings() -> Settings:
    """Testovací nastavení nezávislé na lokálním souboru .env."""
    return Settings(_env_file=None, environment="test")


@pytest.fixture
def client(settings: Settings) -> TestClient:
    """HTTP klient pro volání API bez spuštěného serveru."""
    return TestClient(create_app(settings))
