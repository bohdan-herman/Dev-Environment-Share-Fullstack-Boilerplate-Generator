"""Jedno kolo automatické aktualizace projektů z GitHubu (ručně nebo z cronu).

Použití (ve složce backend):
    python scripts/auto_sync.py

Běžně to dělá plánovač v procesu backendu; skript se hodí na vyzkoušení nebo když
plánovač vypnete (AUTO_SYNC_ENABLED=false) a aktualizaci spouštíte cronem.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app.models  # noqa: E402, F401 – registrace modelů
from app.core.config import get_settings  # noqa: E402
from app.core.database import engine  # noqa: E402
from app.modules.projects.auto_sync import run_auto_sync_once  # noqa: E402


def main() -> int:
    report = run_auto_sync_once(get_settings(), engine)
    if report is None:
        print("Aktualizace právě běží v jiném procesu.")
        return 0
    print(
        f"Zkontrolováno {report.checked}, aktualizováno {report.updated}, chyb {report.failed}"
        + (
            " (přerušeno – GitHub omezil požadavky nebo je nedostupný)"
            if report.interrupted
            else ""
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
