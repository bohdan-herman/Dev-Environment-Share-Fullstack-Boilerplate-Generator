"""Konfigurace aplikace načítaná z proměnných prostředí a souboru .env."""

from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BACKEND_DIR.parent

# Výchozí klíč pro vývoj. V produkci musí být nastaven vlastní (proměnná JWT_SECRET_KEY).
DEV_JWT_SECRET = "dev-nebezpecny-klic-jen-pro-vyvoj-zmenit"


class Settings(BaseSettings):
    """Nastavení aplikace. Každou hodnotu lze přepsat proměnnou prostředí se stejným názvem."""

    # Načítá se .env v kořeni repozitáře a případně backend/.env (ten má přednost).
    model_config = SettingsConfigDict(
        env_file=(ROOT_DIR / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Dev Environment Share"
    environment: Literal["development", "test", "production"] = "development"
    debug: bool = False
    api_prefix: str = "/api"
    # Adresy frontendu, které smí volat API z prohlížeče (CORS), zapisují se jako JSON seznam.
    cors_origins: list[str] = ["http://localhost:5173"]

    database_url: str = "postgresql+psycopg://devshare:devshare@localhost:5432/devshare"
    test_database_url: str = "postgresql+psycopg://devshare:devshare@localhost:5432/devshare_test"

    # Náročnost bcrypt (2^n opakování). 12 je bezpečný výchozí stav,
    # testy používají 4 kvůli rychlosti.
    bcrypt_rounds: int = Field(default=12, ge=4, le=16)

    # Podepisování JWT tokenů.
    jwt_secret_key: str = DEV_JWT_SECRET
    jwt_algorithm: Literal["HS256"] = "HS256"
    access_token_expire_minutes: int = Field(default=15, ge=1, le=24 * 60)

    # Refresh token v httpOnly cookie (JavaScript k němu nemá přístup).
    refresh_token_expire_days: int = Field(default=14, ge=1, le=90)
    refresh_cookie_name: str = "refresh_token"
    # Secure = cookie jen přes HTTPS. Lokálně běží HTTP, v produkci musí být true.
    refresh_cookie_secure: bool = False
    # "none" je potřeba, když frontend a backend běží na různých doménách (Netlify + VPS).
    refresh_cookie_samesite: Literal["lax", "strict", "none"] = "lax"

    # GitHub API. Bez tokenu je limit 60 požadavků za hodinu, s tokenem 5000.
    github_api_url: str = "https://api.github.com"
    github_token: str | None = None
    github_timeout_seconds: float = Field(default=10.0, gt=0, le=60)
    # Falešný GitHub pro end-to-end testy (app/modules/projects/github_fake.py).
    github_fake: bool = False

    # Přihlášení přes OAuth (GitHub, Google). Poskytovatel je dostupný, jen když má nastavené
    # client ID i secret (vytvoří se v nastavení GitHubu / Google Cloud).
    github_oauth_client_id: str | None = None
    github_oauth_client_secret: str | None = None
    google_oauth_client_id: str | None = None
    google_oauth_client_secret: str | None = None
    # Adresa, na které prohlížeč dosáhne na API – z ní se skládá callback pro GitHub/Google
    # (lokálně přes proxy frontendu: http://localhost:5173/api/auth/oauth/github/callback).
    oauth_redirect_base_url: str = "http://localhost:5173"
    # Adresa frontendu, kam se uživatel po přihlášení vrátí.
    frontend_url: str = "http://localhost:5173"
    # Falešní poskytovatelé pro end-to-end testy a ukázky bez klíčů (v produkci zakázáno).
    oauth_fake: bool = False
    # Klíč pro šifrování tokenů v databázi (Fernet); prázdný = odvodí se z JWT_SECRET_KEY.
    # Vygeneruje se v Pythonu: cryptography.fernet.Fernet.generate_key().decode()
    token_encryption_key: str | None = None

    # Kolik projektů smí mít jeden uživatel.
    max_projects_per_user: int = Field(default=20, ge=1, le=1000)

    # Automatická aktualizace projektů z GitHubu – plánovač běží v procesu backendu.
    # Projekt se znovu načte, když od poslední aktualizace uplynul interval; v jednom kole
    # se zpracuje nejvýše auto_sync_batch_size projektů (šetří limit požadavků na GitHub).
    auto_sync_enabled: bool = True
    auto_sync_interval_minutes: int = Field(default=360, ge=5, le=7 * 24 * 60)
    # Projekty autorů s připojeným GitHubem se kontrolují častěji – jdou z jejich vlastního
    # limitu 5000 požadavků za hodinu (kontrola = 2 požadavky, 20 projektů po 2 min ≈ 1200/h).
    auto_sync_connected_interval_minutes: int = Field(default=2, ge=1, le=24 * 60)
    auto_sync_batch_size: int = Field(default=25, ge=1, le=500)

    # Claude API (AI analýza repozitáře). Bez klíče běží zbytek aplikace beze změny.
    # SecretStr: klíč se neukáže ve výpisu nastavení ani v logu.
    anthropic_api_key: SecretStr | None = None
    ai_model: str = Field(default="claude-sonnet-5-6", min_length=1, max_length=100)
    # Jak důkladně model přemýšlí – vyšší hodnota je pomalejší a dražší.
    ai_effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium"
    # Strop délky odpovědi včetně přemýšlení (chrání před nečekanými náklady).
    ai_max_output_tokens: int = Field(default=16_000, ge=1_000, le=64_000)
    ai_timeout_seconds: float = Field(default=180.0, ge=10, le=600)
    # Kolik analýz smí uživatel spustit za měsíc (neúspěšné se nepočítají).
    ai_max_analyses_per_month: int = Field(default=5, ge=1, le=1000)
    # Falešná AI pro testy a ukázky bez klíče (v produkci zakázáno).
    ai_fake: bool = False

    @property
    def auto_sync_active(self) -> bool:
        """Plánovač běží? V testech nikdy (nesmí sahat na GitHub ani na data testů)."""
        return self.auto_sync_enabled and self.environment != "test"

    @property
    def ai_available(self) -> bool:
        """Lze spustit analýzu? V testech jen s falešnou AI – skutečná stojí peníze."""
        if self.ai_fake:
            return True
        return self.anthropic_api_key is not None and self.environment != "test"

    @field_validator("anthropic_api_key", mode="after")
    @classmethod
    def empty_key_is_none(cls, value: SecretStr | None) -> SecretStr | None:
        """Prázdná hodnota v .env (ANTHROPIC_API_KEY=) znamená, že klíč není nastavený."""
        if value is None or not value.get_secret_value().strip():
            return None
        return SecretStr(value.get_secret_value().strip())

    @model_validator(mode="after")
    def check_production_security(self) -> Self:
        """Kontrola bezpečnostního nastavení (tajný klíč, cookie)."""
        if self.environment == "production" and (
            self.jwt_secret_key == DEV_JWT_SECRET or len(self.jwt_secret_key) < 32
        ):
            raise ValueError("V produkci nastavte JWT_SECRET_KEY (alespoň 32 znaků).")
        if self.environment == "production" and not self.refresh_cookie_secure:
            raise ValueError("V produkci musí být REFRESH_COOKIE_SECURE=true.")
        if self.environment == "production" and self.github_fake:
            raise ValueError("V produkci nesmí být zapnuté GITHUB_FAKE.")
        if self.environment == "production" and self.oauth_fake:
            raise ValueError("V produkci nesmí být zapnuté OAUTH_FAKE.")
        if self.environment == "production" and self.ai_fake:
            raise ValueError("V produkci nesmí být zapnuté AI_FAKE.")
        if self.refresh_cookie_samesite == "none" and not self.refresh_cookie_secure:
            raise ValueError("REFRESH_COOKIE_SAMESITE=none vyžaduje REFRESH_COOKIE_SECURE=true.")
        return self


@lru_cache
def get_settings() -> Settings:
    """Vrátí jednu sdílenou instanci nastavení (načte se jen jednou)."""
    return Settings()
