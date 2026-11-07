"""Konfigurace aplikace načítaná z proměnných prostředí a souboru .env."""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Nastavení aplikace. Každou hodnotu lze přepsat proměnnou prostředí se stejným názvem."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Dev Environment Share"
    environment: Literal["development", "test", "production"] = "development"
    debug: bool = False
    api_prefix: str = "/api"
    # Adresy frontendu, které smí volat API z prohlížeče (CORS), zapisují se jako JSON seznam.
    cors_origins: list[str] = ["http://localhost:5173"]


@lru_cache
def get_settings() -> Settings:
    """Vrátí jednu sdílenou instanci nastavení (načte se jen jednou)."""
    return Settings()
