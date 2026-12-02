"""Vstupní schémata modulu auth."""

from typing import Annotated

from pydantic import AfterValidator, BaseModel, BeforeValidator, EmailStr, Field

from app.core.security import validate_password_strength

USERNAME_PATTERN = r"^[A-Za-z0-9_.-]+$"


def _strip(value: object) -> object:
    return value.strip() if isinstance(value, str) else value


def _lower(value: str) -> str:
    return value.lower()


# E-mail se ukládá vždy malými písmeny a bez mezer okolo.
NormalizedEmail = Annotated[EmailStr, BeforeValidator(_strip), AfterValidator(_lower)]


class RegisterRequest(BaseModel):
    """Údaje pro registraci nového uživatele."""

    email: NormalizedEmail
    username: Annotated[
        str,
        Field(
            min_length=3,
            max_length=30,
            pattern=USERNAME_PATTERN,
            description="3–30 znaků: písmena bez diakritiky, číslice, _ . -",
        ),
        BeforeValidator(_strip),
    ]
    password: Annotated[
        str,
        Field(description="Alespoň 8 znaků, písmeno a číslice."),
        AfterValidator(validate_password_strength),
    ]

    model_config = {
        "json_schema_extra": {
            "examples": [{"email": "jan@example.cz", "username": "jan", "password": "Heslo123"}]
        }
    }


class LoginRequest(BaseModel):
    """Přihlašovací údaje. E-mail se neověřuje formátem – špatné údaje vrátí vždy stejnou chybu."""

    email: Annotated[str, Field(min_length=1, max_length=255), BeforeValidator(_strip)]
    password: Annotated[str, Field(min_length=1, max_length=255)]

    model_config = {
        "json_schema_extra": {"examples": [{"email": "jan@example.cz", "password": "Heslo123"}]}
    }


class TokenResponse(BaseModel):
    """Odpověď po úspěšném přihlášení."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int = Field(description="Platnost access tokenu v sekundách.")
