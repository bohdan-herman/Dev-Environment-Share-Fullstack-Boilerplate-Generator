"""Modul auth – registrace, přihlášení a tokeny.

Endpointy přibudou v etapách 11–14.
"""

from fastapi import APIRouter

router = APIRouter(prefix="/auth", tags=["auth"])
