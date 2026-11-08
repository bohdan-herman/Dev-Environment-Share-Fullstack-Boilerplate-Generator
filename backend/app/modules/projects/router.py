"""Modul projects – projekty přidané odkazem na repozitář.

Endpointy přibudou v etapě 21.
"""

from fastapi import APIRouter

router = APIRouter(prefix="/projects", tags=["projects"])
