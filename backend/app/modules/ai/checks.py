"""Porovná odpověď AI s tím, co server zjistil přímo ze souborů.

Rozpor analýzu nezastaví, protože se může mýlit i automatické rozpoznání. Uživatel ho ale
uvidí v upozorněních a sníží se míra jistoty.
"""

from dataclasses import dataclass
from pathlib import PurePosixPath

from app.modules.ai.detection import Detection, detect_project
from app.modules.ai.result import MAX_WARNINGS, AnalysisResult, Confidence
from app.modules.projects.models import Project

TYPE_NAMES = {"nodejs": "Node.js", "python": "Python", "react": "React", "other": "jiný typ"}
DATABASE_NAMES = {
    "postgresql": "PostgreSQL",
    "mysql": "MySQL",
    "mongodb": "MongoDB",
    "redis": "Redis",
}


def repo_folders(project: Project) -> frozenset[str]:
    """Skutečné složky repozitáře, "." = kořen. Odkaz na složku mezi ně nepatří."""
    items = [*project.file_tree, *project.key_files]
    parents = {str(parent) for item in items for parent in PurePosixPath(item["path"]).parents}
    return frozenset(parents | {item["path"] for item in items if item.get("type") == "dir"})


@dataclass(frozen=True)
class ProjectFacts:
    """Údaje o projektu platné v okamžiku, kdy analýza začala."""

    detection: Detection
    # Složky v repozitáři. None = seznam souborů je neúplný, takže se podle něj nedá soudit.
    folders: frozenset[str] | None

    @classmethod
    def from_project(cls, project: Project) -> "ProjectFacts":
        return cls(
            detection=detect_project(project),
            folders=None if project.tree_truncated else repo_folders(project),
        )


def add_warnings(result: AnalysisResult, warnings: list[str]) -> AnalysisResult:
    """Upozornění serveru patří před ta od AI, aby je limit počtu neodřízl."""
    return result.model_copy(update={"warnings": (warnings + result.warnings)[:MAX_WARNINGS]})


def check_result(result: AnalysisResult, facts: ProjectFacts) -> AnalysisResult:
    """Vrátí výsledek doplněný o upozornění na rozpory."""
    warnings: list[str] = []
    confidence: Confidence = result.confidence

    missing = [
        service.path
        for service in result.services
        if service.path and facts.folders is not None and service.path not in facts.folders
    ]
    for path in dict.fromkeys(missing):
        warnings.append(f"Složka {path} v repozitáři není, konfigurace nejspíš nepůjde spustit.")

    detection = facts.detection
    detected_types = {detection.project_type, *(app.kind for app in detection.apps)}
    if detection.project_type != "other" and result.project_type not in detected_types:
        warnings.append(
            f"Podle souborů jde o {TYPE_NAMES[detection.project_type]}, "
            f"AI určila {TYPE_NAMES[result.project_type]}."
        )
    # Bez služeb není co spouštět, databáze pak nechybí. SQLite je jen soubor v projektu.
    if result.services:
        warnings += [
            f"Soubory zmiňují databázi {DATABASE_NAMES[name]}, konfigurace ji neobsahuje."
            for name in detection.databases
            if name in DATABASE_NAMES and name not in result.databases
        ]

    if not warnings:
        return result
    if missing:
        confidence = "low"
    elif confidence == "high":
        confidence = "medium"
    return add_warnings(result, warnings).model_copy(update={"confidence": confidence})
