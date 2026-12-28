"""Testy schématu výsledku analýzy: co projde, co se upraví a co se odmítne."""

import json
from typing import Any

import anthropic
import pytest
from pydantic import ValidationError

from app.modules.ai.fake import FAKE_RESULTS
from app.modules.ai.result import (
    MAX_DESCRIPTION,
    MAX_SERVICES,
    MAX_TECHNOLOGIES,
    MAX_TEXT,
    MAX_VARIABLES,
    MAX_WARNINGS,
    AnalysisResult,
)

SERVICE: dict[str, Any] = {
    "name": "api",
    "path": "backend",
    "image": "python:3.12-slim",
    "install_command": "pip install -r requirements.txt",
    "build_command": None,
    "start_command": "uvicorn app.main:app --host 0.0.0.0",
    "port": 8000,
}
VARIABLE = {
    "name": "PORT",
    "example": "8000",
    "description": "Port serveru.",
    "is_secret": False,
    "is_required": True,
}
RESULT: dict[str, Any] = {
    "project_type": "python",
    "description": "REST API pro správu úkolů.",
    "technologies": ["Python", "FastAPI"],
    "services": [SERVICE],
    "environment": [VARIABLE],
    "databases": ["postgresql"],
    "warnings": [],
    "confidence": "high",
}


def parse(**changes: Any) -> AnalysisResult:
    """Stejně jako odpověď od Claude – z JSON."""
    return AnalysisResult.model_validate_json(json.dumps(RESULT | changes))


def parse_service(**changes: Any) -> Any:
    return parse(services=[SERVICE | changes]).services[0]


def parse_variable(**changes: Any) -> Any:
    return parse(environment=[VARIABLE | changes]).environment[0]


# --- platný výsledek --------------------------------------------------------------------


def test_variable_stored_before_is_required_existed() -> None:
    old = {name: value for name, value in VARIABLE.items() if name != "is_required"}

    assert parse(environment=[old]).environment[0].is_required is True


def test_claude_always_fills_in_is_required() -> None:
    variable = AnalysisResult.model_json_schema()["$defs"]["EnvironmentVariable"]

    assert "is_required" in variable["required"]
    assert "default" not in variable["properties"]["is_required"]


def test_valid_result_is_unchanged() -> None:
    assert parse().model_dump(mode="json") == RESULT


@pytest.mark.parametrize("name", FAKE_RESULTS)
def test_fake_results_are_valid(name: str) -> None:
    result = AnalysisResult.model_validate(FAKE_RESULTS[name])

    assert result.model_dump(mode="json") == FAKE_RESULTS[name]
    assert result.project_type == name


def test_project_that_cannot_run_in_container() -> None:
    result = parse(
        project_type="other", services=[], environment=[], databases=[], confidence="low"
    )

    assert result.services == []


def test_stored_result_can_be_read_again() -> None:
    """Uložený výsledek projde při čtení stejnou kontrolou, nesmí se tím změnit ani spadnout."""
    first = parse(
        description="x" * 9000,
        technologies=["Python"] * 3 + [str(number) for number in range(50)],
        warnings=["Upozornění " * 100],
        environment=[VARIABLE | {"is_secret": True}],
    )

    assert AnalysisResult.model_validate_json(first.model_dump_json()) == first


# --- úprava popisných údajů -------------------------------------------------------------


def test_long_description_is_shortened() -> None:
    description = parse(description="slovo " * 2000).description

    assert len(description) <= MAX_DESCRIPTION
    assert description.endswith("…")


def test_description_keeps_paragraphs_without_invisible_characters() -> None:
    text = "  První\u0000 odstavec.\r\n\r\n \n\nDruhý \u202eodstavec\u200b.\n"

    assert parse(description=text).description == "První odstavec.\n\nDruhý odstavec."


def test_technologies_are_unique_and_keep_order() -> None:
    technologies = [" React ", "Vite", "react", "", "Node.js\n", "Vite"]

    assert parse(technologies=technologies).technologies == ["React", "Vite", "Node.js"]


def test_too_many_items_are_cut() -> None:
    numbers = [str(number) for number in range(100)]
    result = parse(
        technologies=numbers,
        warnings=numbers,
        environment=[VARIABLE | {"name": f"X{number}"} for number in numbers],
    )

    assert result.technologies == numbers[:MAX_TECHNOLOGIES]
    assert result.warnings == numbers[:MAX_WARNINGS]
    assert len(result.environment) == MAX_VARIABLES


def test_texts_are_on_one_line() -> None:
    variable = parse_variable(example="a\nb", description="Popis\t proměnné " * 50)

    assert variable.example == "a b"
    assert "\t" not in variable.description
    assert len(variable.description) <= MAX_TEXT


def test_repeated_variables_and_databases() -> None:
    result = parse(
        environment=[VARIABLE, VARIABLE | {"example": "1"}], databases=["redis", "redis", "mysql"]
    )

    assert [(item.name, item.example) for item in result.environment] == [("PORT", "8000")]
    assert result.databases == ["redis", "mysql"]


def test_example_of_secret_is_forgotten() -> None:
    assert parse_variable(name="API_KEY", example="skutečný klíč", is_secret=True).example == ""


# --- údaje pro spuštění -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("", ""),
        (".", ""),
        ("./", ""),
        ("./backend/", "backend"),
        ("apps//web", "apps/web"),
        ("packages/@scope/web", "packages/@scope/web"),
        ("Můj projekt", "Můj projekt"),
    ],
)
def test_path(path: str, expected: str) -> None:
    assert parse_service(path=path).path == expected


def test_empty_command_means_none() -> None:
    service = parse_service(install_command="  ", build_command="", start_command=" npm start ")

    assert (service.install_command, service.build_command) == (None, None)
    assert service.start_command == "npm start"


def test_service_without_port() -> None:
    assert parse_service(name="worker", port=None).port is None


@pytest.mark.parametrize(
    "image",
    ["node:24-alpine", "python:3.12-slim", "ghcr.io/astral-sh/uv:python3.12-alpine", "nginx:1"],
)
def test_image(image: str) -> None:
    assert parse_service(image=image).image == image


@pytest.mark.parametrize(
    "changes",
    [
        {"name": ""},
        {"name": "Moje API"},
        {"name": "api\n"},
        {"name": "a" * 32},
        {"path": ".."},
        {"path": "a/../../b"},
        {"path": "/etc"},
        {"path": "a\nb"},
        {"path": "a\\b"},
        {"path": "$(id)"},
        {"path": "a" * 201},
        {"image": "node"},
        {"image": ""},
        {"image": "node:24\nRUN id"},
        {"image": "node:24 AS x"},
        {"image": "node:" + "1" * 200},
        {"start_command": ""},
        {"start_command": None},
        {"start_command": "npm start\nUSER root"},
        {"start_command": "npm start\rUSER root"},
        {"start_command": "npm start\u2028USER root"},
        {"start_command": "x" * 501},
        {"install_command": "npm ci\nUSER root"},
        {"build_command": "npm run\u0000 build"},
        {"port": 0},
        {"port": 65536},
        {"port": "http"},
    ],
    ids=repr,
)
def test_invalid_service_is_rejected(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError) as error:
        parse_service(**changes)

    assert error.value.errors()[0]["loc"][:3] == ("services", 0, *changes)


@pytest.mark.parametrize("name", ["", "1A", "MOJE-HESLO", "A B", "A=1", "A\nB", "Ž", "A" * 101])
def test_invalid_variable_name_is_rejected(name: str) -> None:
    with pytest.raises(ValidationError):
        parse_variable(name=name)


@pytest.mark.parametrize(
    "changes",
    [
        {"project_type": "java"},
        {"confidence": "100 %"},
        {"databases": ["oracle"]},
        {"description": ""},
        {"description": " \n\u200b "},
        {"services": [SERVICE, SERVICE]},
        {"services": [SERVICE | {"name": f"s{n}"} for n in range(MAX_SERVICES + 1)]},
        {"technologies": "Python"},
        {"warnings": [5]},
    ],
)
def test_invalid_result_is_rejected(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        parse(**changes)


@pytest.mark.parametrize("field", RESULT)
def test_every_field_is_required(field: str) -> None:
    data = {key: value for key, value in RESULT.items() if key != field}

    with pytest.raises(ValidationError, match=field):
        AnalysisResult.model_validate(data)


# --- schéma pro Claude API --------------------------------------------------------------


def objects(schema: dict[str, Any]) -> list[dict[str, Any]]:
    return [schema, *schema["$defs"].values()]


def test_schema_is_supported_by_api() -> None:
    schema = anthropic.transform_schema(AnalysisResult)

    for item in objects(schema):
        # Nepovinná pole a neznámé klíče API nepodporuje nebo zdražují překlad schématu.
        assert item["additionalProperties"] is False
        assert item["required"] == list(item["properties"])
    for keyword in ("minLength", "maxLength", "pattern", "minimum", "maximum", "maxItems"):
        assert f'"{keyword}":' not in json.dumps(schema)


def test_important_fields_explain_what_to_fill_in() -> None:
    """Popisy polí jsou součástí zadání, nové pole bez popisu by Claude musel hádat."""
    schema = anthropic.transform_schema(AnalysisResult)

    for item in objects(schema):
        for name, field in item["properties"].items():
            assert field["description"][0] != "{", name
