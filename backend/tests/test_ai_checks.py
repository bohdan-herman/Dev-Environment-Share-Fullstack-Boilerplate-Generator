"""Testy porovnání odpovědi AI se soubory projektu."""

from typing import Any

import pytest

from app.modules.ai.checks import ProjectFacts, check_result
from app.modules.ai.result import MAX_WARNINGS, AnalysisResult
from tests.test_ai_detection import VITE, make_project, package
from tests.test_ai_result import RESULT, SERVICE

FILES: dict[str, Any] = {
    "backend/requirements.txt": "fastapi\npsycopg\n",
    "frontend/package.json": package("react", "vite", scripts=VITE),
}


def check(files: dict[str, Any] | None = None, *others: str, **changes: Any) -> AnalysisResult:
    truncated = changes.pop("tree_truncated", False)
    project = make_project(FILES if files is None else files, *others, tree_truncated=truncated)
    answer = AnalysisResult.model_validate(RESULT | changes)
    return check_result(answer, ProjectFacts.from_project(project))


def service(path: str) -> dict[str, Any]:
    return SERVICE | {"path": path}


def test_correct_answer_is_unchanged() -> None:
    assert check() == AnalysisResult.model_validate(RESULT)


def test_missing_folder() -> None:
    result = check(services=[service("server")], warnings=["Od AI."])

    assert result.warnings == [
        "Složka server v repozitáři není, konfigurace nejspíš nepůjde spustit.",
        "Od AI.",
    ]
    assert result.confidence == "low"


@pytest.mark.parametrize("path", ["", "apps", "apps/web", "apps/web/src"])
def test_existing_folder(path: str) -> None:
    files = {"requirements.txt": "fastapi\n"}

    result = check(files, "apps/web/src/index.ts", services=[service(path)], databases=[])

    assert result.warnings == []


def test_file_is_not_a_folder() -> None:
    result = check(services=[service("backend/requirements.txt")])

    assert result.confidence == "low"


def test_folder_is_not_checked_in_incomplete_tree() -> None:
    assert check(services=[service("server")], tree_truncated=True).warnings == []


@pytest.mark.parametrize(
    ("project_type", "warnings"),
    [
        ("python", []),
        # Část monorepa.
        ("react", []),
        ("nodejs", ["Podle souborů jde o Python, AI určila Node.js."]),
        ("other", ["Podle souborů jde o Python, AI určila jiný typ."]),
    ],
)
def test_project_type(project_type: str, warnings: list[str]) -> None:
    result = check(project_type=project_type)

    assert result.warnings == warnings
    assert result.confidence == ("medium" if warnings else "high")


def test_unknown_type_cannot_be_compared() -> None:
    assert check({"README.md": "# Projekt"}, services=[service("")]).warnings == []


def test_missing_database() -> None:
    result = check(databases=["redis"])

    assert result.warnings == ["Soubory zmiňují databázi PostgreSQL, konfigurace ji neobsahuje."]
    assert result.confidence == "medium"


def test_database_is_not_needed() -> None:
    sqlite = {"requirements.txt": "fastapi\naiosqlite\n"}

    assert check(sqlite, services=[service("")], databases=[]).warnings == []
    assert check(services=[], databases=[]).warnings == []


def test_confidence_is_never_raised() -> None:
    assert check(databases=[], confidence="low").confidence == "low"
    assert check(confidence="medium").confidence == "medium"


def test_own_warnings_have_priority_in_full_list() -> None:
    result = check(databases=[], warnings=[f"Upozornění {n}." for n in range(MAX_WARNINGS)])

    assert len(result.warnings) == MAX_WARNINGS
    assert result.warnings[0].startswith("Soubory zmiňují")
    assert AnalysisResult.model_validate(result.model_dump()) == result
