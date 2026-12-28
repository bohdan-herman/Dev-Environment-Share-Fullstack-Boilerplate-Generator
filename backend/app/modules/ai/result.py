"""Výsledek analýzy – tvar, ve kterém Claude odpovídá.

Popisy polí jsou součástí zadání, Claude je vidí spolu se schématem. API samo hlídá jen názvy
polí, typy a výčty hodnot. Délky, rozsahy a tvary textů proto kontroluje až server:

- co jen popisuje projekt (popis, technologie, upozornění…), se zkrátí nebo uklidí, aby
  kvůli drobnosti nepropadla celá zaplacená analýza,
- z čeho se skládají soubory ke spuštění (příkazy, porty, názvy, cesty), musí být v pořádku,
  jinak se odpověď odmítne jako neplatná.
"""

import re
from collections.abc import Callable
from typing import Annotated, Any, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    model_validator,
)

ProjectType = Literal["nodejs", "python", "react", "other"]
Database = Literal["postgresql", "mysql", "mongodb", "redis", "sqlite"]
Confidence = Literal["high", "medium", "low"]

MAX_DESCRIPTION = 5000
MAX_TEXT = 300
MAX_COMMAND = 500
MAX_TECHNOLOGIES = 20
MAX_SERVICES = 8
MAX_VARIABLES = 50
MAX_WARNINGS = 10

# Řídicí a neviditelné znaky, které umí změnit směr textu nebo rozbít uložení do databáze.
_INVISIBLE = re.compile(
    r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u200b\u200e\u200f\u2028-\u202e\u2066-\u2069\ud800-\udfff]"
)


def remove_invisible(text: str) -> str:
    return _INVISIBLE.sub("", text)


# --- Úprava popisných textů ---------------------------------------------------------------


def _shorten(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _paragraphs(value: Any) -> Any:
    """Delší text: odstavce zůstanou, zmizí neviditelné znaky a nadbytečné prázdné řádky."""
    if not isinstance(value, str):
        return value
    text = _INVISIBLE.sub("", value.replace("\r\n", "\n")).strip()
    return _shorten(re.sub(r"\n\s*\n", "\n\n", text), MAX_DESCRIPTION)


def _line(limit: int) -> Callable[[Any], Any]:
    """Krátký text na jednom řádku."""

    def clean(value: Any) -> Any:
        if not isinstance(value, str):
            return value
        return _shorten(" ".join(_INVISIBLE.sub("", value).split()), limit)

    return clean


def _tidy_list(limit: int) -> Callable[[list[str]], list[str]]:
    """Bez prázdných položek a opakování, nejvýše `limit` prvních."""

    def tidy(items: list[str]) -> list[str]:
        unique: dict[str, str] = {}
        for item in items:
            if item:
                unique.setdefault(item.casefold(), item)
        return list(unique.values())[:limit]

    return tidy


# --- Údaje pro soubory ke spuštění --------------------------------------------------------


def _folder(value: str) -> str:
    """Složka uvnitř repozitáře bez ./ a koncového lomítka, "" = kořen."""
    path = value.strip()
    if path.startswith("/") or not re.fullmatch(r"[\w.@/+ -]*", path):
        raise ValueError("Neplatná cesta ke složce.")
    parts = [part for part in path.split("/") if part not in ("", ".")]
    if ".." in parts:
        raise ValueError("Cesta vede mimo repozitář.")
    return "/".join(parts)


def _command(value: Any) -> Any:
    """Prázdný příkaz znamená žádný. Víc řádků nebo řídicí znaky do Dockerfile nesmí."""
    if not isinstance(value, str):
        return value
    command = value.strip()
    if "\n" in command or _INVISIBLE.search(command):
        raise ValueError("Příkaz musí být na jednom řádku.")
    return command or None


Text = Annotated[str, BeforeValidator(_line(MAX_TEXT))]
Label = Annotated[str, BeforeValidator(_line(60))]
Command = Annotated[str, Field(max_length=MAX_COMMAND)]
OptionalCommand = Annotated[Command | None, BeforeValidator(_command)]


class Service(BaseModel):
    """Jedna část projektu, která běží ve vlastním kontejneru."""

    name: str = Field(
        pattern=r"^[a-z][a-z0-9-]{0,30}$",
        description="Krátký název malými písmeny bez diakritiky, např. web, api, worker.",
    )
    path: Annotated[str, AfterValidator(_folder)] = Field(
        max_length=200,
        description="Složka služby v repozitáři, např. backend. Pro kořen prázdný text.",
    )
    image: str = Field(
        max_length=200,
        pattern=r"^[a-z0-9][a-z0-9._/-]*:[A-Za-z0-9_][A-Za-z0-9_.-]*$",
        description="Oficiální Docker image s verzí, např. node:24-alpine nebo python:3.12-slim.",
    )
    install_command: OptionalCommand = Field(
        description="Instalace závislostí ve složce služby. null, když není potřeba."
    )
    build_command: OptionalCommand = Field(
        description="Sestavení před spuštěním, např. npm run build. null, když není potřeba."
    )
    start_command: Annotated[Command, BeforeValidator(_command)] = Field(
        min_length=1,
        description="Spuštění služby jedním řádkem. Webový server musí naslouchat na 0.0.0.0.",
    )
    port: Annotated[int, Field(ge=1, le=65535)] | None = Field(
        description="Port, na kterém služba uvnitř kontejneru naslouchá. null, když žádný nemá."
    )


def _always_send_is_required(schema: dict[str, Any]) -> None:
    """Claude má pole vyplnit vždy, výchozí hodnota je jen pro dřív uložené výsledky."""
    del schema["properties"]["is_required"]["default"]
    schema["required"].append("is_required")


class EnvironmentVariable(BaseModel):
    """Proměnná prostředí, kterou projekt čte."""

    model_config = ConfigDict(json_schema_extra=_always_send_is_required)

    name: str = Field(
        max_length=100,
        pattern=r"^[A-Za-z_][A-Za-z0-9_]*$",
        description="Název přesně tak, jak ho projekt čte, např. DATABASE_URL.",
    )
    example: Text = Field(
        description="Ukázková hodnota pro lokální spuštění. U tajných hodnot prázdný text."
    )
    description: Text = Field(description="K čemu proměnná slouží, česky jednou větou.")
    is_secret: bool = Field(description="Heslo, klíč, token nebo jiná tajná hodnota.")
    is_required: bool = Field(
        default=True,
        description="true, když se projekt bez hodnoty nespustí. false u volitelných funkcí, "
        "např. odesílání e-mailů nebo hlášení chyb.",
    )

    @model_validator(mode="after")
    def forget_secret_example(self) -> "EnvironmentVariable":
        """U tajné proměnné se ukázka zahodí – mohla by to být skutečná hodnota z repozitáře."""
        if self.is_secret:
            self.example = ""
        return self


def _unique_variables(items: list[EnvironmentVariable]) -> list[EnvironmentVariable]:
    unique: dict[str, EnvironmentVariable] = {}
    for item in items:
        unique.setdefault(item.name, item)
    return list(unique.values())[:MAX_VARIABLES]


def _unique_databases(items: list[Database]) -> list[Database]:
    return list(dict.fromkeys(items))


class AnalysisResult(BaseModel):
    """Popis projektu a údaje, ze kterých server složí konfiguraci ke spuštění."""

    project_type: ProjectType = Field(
        description="Hlavní typ projektu. other, když to není Node.js, Python ani React."
    )
    description: Annotated[str, BeforeValidator(_paragraphs)] = Field(
        min_length=1,
        description="Popis projektu česky, 2 až 4 krátké odstavce: co dělá, pro koho je a jak "
        "je postavený. Prostý text bez nadpisů a formátování.",
    )
    technologies: Annotated[list[Label], AfterValidator(_tidy_list(MAX_TECHNOLOGIES))] = Field(
        description="Hlavní jazyky, frameworky a nástroje, nejdůležitější první. Jen názvy."
    )
    services: list[Service] = Field(
        max_length=MAX_SERVICES,
        description="Spustitelné části projektu bez databází. Prázdné pole, když se projekt "
        "v kontejneru spustit nedá (knihovna, mobilní aplikace, hra).",
    )
    environment: Annotated[list[EnvironmentVariable], AfterValidator(_unique_variables)] = Field(
        description="Proměnné prostředí potřebné ke spuštění."
    )
    databases: Annotated[list[Database], AfterValidator(_unique_databases)] = Field(
        description="Databáze, které projekt ke spuštění potřebuje."
    )
    warnings: Annotated[list[Text], AfterValidator(_tidy_list(MAX_WARNINGS))] = Field(
        description="Česky, co je nejisté, chybí nebo musí uživatel udělat ručně."
    )
    confidence: Confidence = Field(
        description="Jak jisté je, že se projekt s těmito údaji spustí: high, medium, low."
    )

    @model_validator(mode="after")
    def check_service_names(self) -> "AnalysisResult":
        names = [service.name for service in self.services]
        if len(names) != len(set(names)):
            raise ValueError("Dvě služby mají stejný název.")
        return self
