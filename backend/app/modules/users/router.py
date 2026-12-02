"""Modul users – uživatelské účty.

Endpointy přibudou s registrací a profilem uživatele.
"""

from fastapi import APIRouter

router = APIRouter(prefix="/users", tags=["users"])
