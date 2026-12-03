"""Šifrování citlivých hodnot uložených v databázi (např. přístupový token ke GitHubu).

Používá Fernet (AES-128-CBC + HMAC-SHA256) z knihovny cryptography. Klíč je
TOKEN_ENCRYPTION_KEY; když není nastavený, odvodí se z JWT_SECRET_KEY. Po změně klíče
nejdou staré hodnoty rozšifrovat – aplikace je pak bere jako neexistující (uživatel
připojí GitHub znovu).
"""

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings


def _fernet() -> Fernet:
    settings = get_settings()
    key = settings.token_encryption_key
    if not key:
        digest = hashlib.sha256(f"token-encryption:{settings.jwt_secret_key}".encode()).digest()
        key = base64.urlsafe_b64encode(digest).decode()
    return Fernet(key)


def encrypt_secret(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt_secret(value: str | None) -> str | None:
    """Rozšifrovaná hodnota, nebo None (chybí, je poškozená nebo jiným klíčem)."""
    if not value:
        return None
    try:
        return _fernet().decrypt(value.encode()).decode()
    except (InvalidToken, ValueError):
        return None
