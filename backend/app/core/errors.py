"""Jednotné zpracování chyb API.

Každá chyba se vrací ve stejném tvaru:

    {"error": {"code": "not_found", "message": "Záznam nebyl nalezen.", "details": null}}

- code     – strojově čitelný kód, podle kterého se rozhoduje frontend,
- message  – srozumitelná zpráva pro uživatele (česky),
- details  – doplňující informace, např. seznam chybných polí formuláře.
"""

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("app.errors")


class AppError(Exception):
    """Základní chyba aplikace. Moduly ji vyhazují místo ručního skládání odpovědí."""

    status_code: int = 400
    code: str = "bad_request"
    message: str = "Požadavek nelze zpracovat."
    # Doplňující HTTP hlavičky odpovědi (např. WWW-Authenticate u chyby 401).
    headers: dict[str, str] | None = None

    def __init__(
        self, message: str | None = None, *, code: str | None = None, details: Any = None
    ) -> None:
        self.message = message or self.message
        self.code = code or self.code
        self.details = details
        super().__init__(self.message)


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"
    message = "Záznam nebyl nalezen."


class ConflictError(AppError):
    status_code = 409
    code = "conflict"
    message = "Záznam již existuje."


class UnauthorizedError(AppError):
    status_code = 401
    code = "unauthorized"
    message = "Je potřeba se přihlásit."
    headers = {"WWW-Authenticate": "Bearer"}


class ForbiddenError(AppError):
    status_code = 403
    code = "forbidden"
    message = "K této akci nemáte oprávnění."


class ServiceUnavailableError(AppError):
    status_code = 503
    code = "service_unavailable"
    message = "Služba je dočasně nedostupná."


# Kódy a zprávy pro chyby, které vznikají mimo aplikaci (routing, Starlette).
HTTP_ERRORS: dict[int, tuple[str, str]] = {
    400: ("bad_request", "Požadavek nelze zpracovat."),
    401: ("unauthorized", "Je potřeba se přihlásit."),
    403: ("forbidden", "K této akci nemáte oprávnění."),
    404: ("not_found", "Požadovaná adresa neexistuje."),
    405: ("method_not_allowed", "Tato metoda není pro danou adresu povolena."),
}


def error_response(
    status_code: int,
    code: str,
    message: str,
    details: Any = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    """Sestaví odpověď s chybou v jednotném formátu."""
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message, "details": details}},
        headers=headers,
    )


async def app_error_handler(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, AppError)
    return error_response(exc.status_code, exc.code, exc.message, exc.details, exc.headers)


async def http_error_handler(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    code, message = HTTP_ERRORS.get(exc.status_code, ("http_error", "Požadavek se nezdařil."))
    # Vlastní text předaný do HTTPException(detail=...) má přednost před výchozí zprávou.
    if isinstance(exc.detail, str) and exc.detail not in {"Not Found", "Method Not Allowed"}:
        message = exc.detail
    return error_response(exc.status_code, code, message, headers=exc.headers)


async def validation_error_handler(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    details = [
        {
            "field": ".".join(str(part) for part in err["loc"]),
            # Chyby z vlastních validátorů mají od Pydanticu prefix "Value error, ".
            "message": err["msg"].removeprefix("Value error, "),
        }
        for err in exc.errors()
    ]
    return error_response(422, "validation_error", "Neplatná vstupní data.", details)


async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    # Podrobnosti chyby se zapíšou jen do logu, klient je nikdy nevidí.
    logger.exception("Neošetřená chyba při %s %s", request.method, request.url.path)
    return error_response(500, "internal_error", "Na serveru došlo k neočekávané chybě.")


def register_error_handlers(app: FastAPI) -> None:
    """Zaregistruje handlery chyb do aplikace."""
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(StarletteHTTPException, http_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(Exception, unhandled_error_handler)
