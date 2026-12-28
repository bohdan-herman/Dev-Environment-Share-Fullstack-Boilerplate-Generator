"""Spouštění AI analýzy na pozadí.

Volání Claude API může trvat minuty, proto analýza běží ve vlastním vlákně mimo HTTP
požadavek. Stav je v databázi: pending → running → succeeded / failed.

Přerušené analýzy: proces drží pro každou svou analýzu zámek v PostgreSQL
(pg_advisory_lock). Když skončí nebo spadne, databáze zámky uvolní. Nedokončená analýza
bez zámku je tedy určitě přerušená, a naopak analýza jiného běžícího procesu se neoznačí.
"""

import logging
import threading
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Connection, Engine, func, select, text, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, defer

from app.core.config import get_settings
from app.core.errors import AppError, ConflictError, NotFoundError
from app.modules.ai.analysis_errors import (
    ERROR_INTERNAL,
    ERROR_INTERRUPTED,
    ERROR_PROJECT_DELETED,
)
from app.modules.ai.checks import ProjectFacts, add_warnings, check_result, repo_folders
from app.modules.ai.client import AiNotConfiguredError, AiOutputError, AiUsage, create_ai_client
from app.modules.ai.context import AiContext, build_context
from app.modules.ai.models import ACTIVE_STATUSES, Analysis
from app.modules.ai.prompts import PROMPT_VERSION, SYSTEM_PROMPT, build_prompt
from app.modules.ai.result import AnalysisResult
from app.modules.ai.security import config_problems
from app.modules.ai.templates import ConfigSource, build_config
from app.modules.project_config.service import store_ai_version
from app.modules.projects.models import Project
from app.modules.projects.service import project_not_found
from app.modules.users.models import User

logger = logging.getLogger("app.ai")

# Kolik analýz smí jeden proces počítat najednou, další čekají ve stavu pending.
MAX_PARALLEL_ANALYSES = 3
# Neúspěšné analýzy se do limitu nepočítají, i ony ale mohou stát peníze. Všech pokusů
# za měsíc proto smí být nejvýše tolikrát víc než povolených analýz.
MAX_ATTEMPTS_FACTOR = 4
# Kolik posledních analýz vrací historie projektu.
MAX_HISTORY = 50

SessionFactory = Callable[[], Session]


class AnalysisAlreadyRunningError(ConflictError):
    code = "analysis_already_running"
    message = "Analýza tohoto projektu už probíhá."


class RepositoryEmptyError(AppError):
    status_code = 422
    code = "repository_empty"
    message = "Repozitář je prázdný, není co analyzovat."


class AnalysisLimitError(AppError):
    status_code = 429
    code = "analysis_limit_reached"


class AnalysisNotFoundError(NotFoundError):
    code = "analysis_not_found"
    message = "Analýza nebyla nalezena."


# --- Měsíční limit ------------------------------------------------------------------------


@dataclass(frozen=True)
class AnalysisQuota:
    """Kolik analýz uživatel tento měsíc spustil a kolik smí."""

    used: int
    limit: int
    # Všechny pokusy včetně neúspěšných.
    attempts: int
    resets_at: datetime

    @property
    def remaining(self) -> int:
        remaining = min(self.limit - self.used, self.max_attempts - self.attempts)
        return max(remaining, 0)

    @property
    def max_attempts(self) -> int:
        return self.limit * MAX_ATTEMPTS_FACTOR


def month_bounds(now: datetime) -> tuple[datetime, datetime]:
    """Začátek tohoto a dalšího měsíce (v UTC)."""
    start = now.astimezone(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    end = (
        start.replace(year=start.year + 1, month=1)
        if start.month == 12
        else start.replace(month=start.month + 1)
    )
    return start, end


def get_quota(db: Session, user_id: uuid.UUID, now: datetime | None = None) -> AnalysisQuota:
    """Počítají se probíhající a úspěšné analýzy, i když už projekt neexistuje."""
    start, end = month_bounds(now or datetime.now(UTC))
    attempts, failed = db.execute(
        select(func.count(), func.count().filter(Analysis.status == "failed")).where(
            Analysis.user_id == user_id, Analysis.created_at >= start, Analysis.created_at < end
        )
    ).one()
    return AnalysisQuota(
        used=attempts - failed,
        limit=get_settings().ai_max_analyses_per_month,
        attempts=attempts,
        resets_at=end,
    )


def check_limit(db: Session, user_id: uuid.UUID) -> None:
    """Uživatel může spustit další analýzu? (Jinak 429 analysis_limit_reached.)

    Zamkne řádek uživatele do konce transakce, takže limit nepřekročí ani souběžné
    požadavky u různých projektů.
    """
    db.execute(select(User.id).where(User.id == user_id).with_for_update())
    quota = get_quota(db, user_id)
    if quota.remaining > 0:
        return
    message = (
        f"Vyčerpali jste měsíční limit analýz ({quota.limit})."
        if quota.used >= quota.limit
        else "Tento měsíc už bylo příliš mnoho neúspěšných analýz."
    )
    raise AnalysisLimitError(
        message, details={"limit": quota.limit, "resets_at": quota.resets_at.isoformat()}
    )


# --- Čtení --------------------------------------------------------------------------------


def list_analyses(db: Session, project_id: uuid.UUID) -> list[Analysis]:
    """Poslední analýzy projektu, nejnovější první. Výsledky se nenačítají."""
    return list(
        db.scalars(
            select(Analysis)
            .options(defer(Analysis.result))
            .where(Analysis.project_id == project_id)
            .order_by(Analysis.created_at.desc(), Analysis.id)
            .limit(MAX_HISTORY)
        )
    )


def get_analysis(db: Session, project_id: uuid.UUID, analysis_id: uuid.UUID) -> Analysis:
    analysis = db.get(Analysis, analysis_id)
    if analysis is None or analysis.project_id != project_id:
        raise AnalysisNotFoundError()
    return analysis


def get_last_result(db: Session, project_id: uuid.UUID) -> Analysis | None:
    """Poslední úspěšná analýza projektu. Pozdější neúspěch její výsledek neskryje."""
    return db.scalar(
        select(Analysis)
        .where(Analysis.project_id == project_id, Analysis.status == "succeeded")
        .order_by(Analysis.created_at.desc(), Analysis.id)
        .limit(1)
    )


# --- Založení ---------------------------------------------------------------------------


def create_analysis(
    db: Session, project: Project, user_id: uuid.UUID, analysis_id: uuid.UUID | None = None
) -> Analysis:
    """Založí analýzu ve stavu pending. Spouští se přes AnalysisRunner.start.

    Chyby: 503 AI není zapnutá, 422 prázdný repozitář, 409 analýza projektu už běží,
    429 vyčerpaný měsíční limit.
    """
    settings = get_settings()
    if not settings.ai_available:
        raise AiNotConfiguredError()
    if not project.file_tree and not project.key_files:
        raise RepositoryEmptyError()

    # Analýza přerušená pádem jiného procesu nesmí projekt navždy zablokovat.
    fail_interrupted(db, project.id)
    if db.scalar(
        select(Analysis.id).where(
            Analysis.project_id == project.id, Analysis.status.in_(ACTIVE_STATUSES)
        )
    ):
        raise AnalysisAlreadyRunningError()
    check_limit(db, user_id)
    analysis = Analysis(
        id=analysis_id or uuid.uuid4(),
        project_id=project.id,
        user_id=user_id,
        commit_sha=project.commit_sha,
        model=settings.ai_model,
        prompt_version=PROMPT_VERSION,
    )
    db.add(analysis)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        # Hlídá to databáze, takže neprojdou ani dva požadavky ve stejnou chvíli.
        if "uq_analyses_active_project" in str(exc.orig):
            raise AnalysisAlreadyRunningError() from exc
        # Projekt mezitím někdo smazal.
        if "fk_analyses_project_id_projects" in str(exc.orig):
            raise project_not_found() from exc
        raise
    db.refresh(analysis)
    return analysis


# --- Průběh -----------------------------------------------------------------------------


@dataclass(frozen=True)
class _Task:
    """Co je potřeba k výpočtu, když už databáze není otevřená."""

    prompt: str
    input_notes: list[str]
    facts: ProjectFacts
    config_source: ConfigSource
    folders: frozenset[str]


def _start(db: Session, analysis_id: uuid.UUID) -> _Task | None:
    """Převede analýzu do stavu running a připraví zadání. None = není co počítat."""
    analysis = db.scalar(
        select(Analysis)
        .where(Analysis.id == analysis_id, Analysis.status == "pending")
        .with_for_update()
    )
    if analysis is None:
        return None
    project = db.get(Project, analysis.project_id) if analysis.project_id else None
    if project is None:
        _finish(db, analysis_id, error_code=ERROR_PROJECT_DELETED)
        return None
    analysis.status = "running"
    analysis.started_at = datetime.now(UTC)
    # Během čekání se projekt mohl aktualizovat – platí verze, která se opravdu analyzuje.
    analysis.commit_sha = project.commit_sha
    context = build_context(project)
    facts = ProjectFacts.from_project(project)
    task = _Task(
        prompt=build_prompt(context, facts.detection),
        input_notes=_input_notes(context),
        facts=facts,
        config_source=ConfigSource.from_project(project),
        folders=repo_folders(project),
    )
    db.commit()
    return task


def _finish(
    db: Session,
    analysis_id: uuid.UUID,
    *,
    error_code: str | None = None,
    result: dict[str, Any] | None = None,
    model: str | None = None,
    usage: AiUsage | None = None,
) -> None:
    """Uloží konec analýzy, po úspěchu i konfiguraci projektu. Ukončenou analýzu nepřepíše."""
    usage = usage or AiUsage()
    project_id = None
    if result is not None:
        # Zámek nejdřív na projekt, stejně jako při jeho mazání – jinak hrozí uváznutí.
        project_id = db.scalar(
            select(Project.id)
            .join(Analysis, Analysis.project_id == Project.id)
            .where(Analysis.id == analysis_id)
            .with_for_update(read=True, key_share=True, of=Project)
        )
    values: dict[str, Any] = {
        "status": "failed" if error_code else "succeeded",
        "error_code": error_code,
        "result": result,
        "input_tokens": usage.input_tokens,
        "output_tokens": usage.output_tokens,
        "finished_at": datetime.now(UTC),
    }
    if model:
        values["model"] = model
    finished = db.execute(
        update(Analysis)
        .where(Analysis.id == analysis_id, Analysis.status.in_(ACTIVE_STATUSES))
        .values(**values)
        .returning(Analysis.commit_sha)
        .execution_options(synchronize_session=False)
    ).one_or_none()
    if finished and result is not None and project_id is not None:
        store_ai_version(db, project_id, analysis_id, finished.commit_sha, result, keep_edits=True)
    db.commit()


def _input_notes(context: AiContext) -> list[str]:
    """Co má uživatel vědět o vstupu: vynechané soubory a skryté hodnoty."""
    notes = [omission.message for omission in context.omissions]
    if context.masked_secrets:
        notes.append(f"počet skrytých tajných hodnot: {context.masked_secrets}")
    return notes


def run_analysis(analysis_id: uuid.UUID, session_factory: SessionFactory) -> None:
    """Provede jednu analýzu od začátku do konce. Nikdy nevyhodí výjimku.

    Během čekání na AI není otevřená žádná transakce ani připojení k databázi.
    """
    try:
        with session_factory() as db:
            task = _start(db, analysis_id)
        if task is None:
            return
        with create_ai_client() as client:
            answer = client.generate(
                system=SYSTEM_PROMPT, prompt=task.prompt, schema=AnalysisResult
            )
        output = check_result(answer.output, task.facts)
        files = build_config(output, task.config_source)
        if files and (
            problems := config_problems(files, task.folders, task.config_source.project_name)
        ):
            # Popis projektu platí dál, jen ho nejde spustit.
            logger.warning("Analýza %s: konfigurace neprošla kontrolou", analysis_id)
            files = []
            output = add_warnings(
                output,
                [f"Konfigurace neprošla bezpečnostní kontrolou. {problems[0].message}"],
            )
        result = output.model_dump(mode="json") | {
            "input_notes": task.input_notes,
            "files": [asdict(item) for item in files],
        }
        with session_factory() as db:
            _finish(db, analysis_id, result=result, model=answer.model, usage=answer.usage)
        logger.info("Analýza %s dokončena", analysis_id)
    except AppError as exc:
        logger.warning("Analýza %s se nepovedla: %s", analysis_id, exc.code)
        # Nepoužitelná odpověď tokeny také spotřebovala.
        usage = exc.usage if isinstance(exc, AiOutputError) else None
        _fail(session_factory, analysis_id, exc.code, usage)
    except Exception:
        logger.exception("Analýza %s skončila neočekávanou chybou", analysis_id)
        _fail(session_factory, analysis_id, ERROR_INTERNAL)


def _fail(
    session_factory: SessionFactory,
    analysis_id: uuid.UUID,
    error_code: str,
    usage: AiUsage | None = None,
) -> None:
    try:
        with session_factory() as db:
            _finish(db, analysis_id, error_code=error_code, usage=usage)
    except SQLAlchemyError:
        # Databáze je nedostupná – analýzu uzavře fail_interrupted při dalším dotazu na její stav.
        logger.exception("Konec analýzy %s se nepodařilo uložit", analysis_id)


# --- Přerušené analýzy ------------------------------------------------------------------


def lock_key(analysis_id: uuid.UUID) -> int:
    """Číslo zámku v PostgreSQL (bigint) odvozené z id analýzy."""
    return int.from_bytes(analysis_id.bytes[:8], signed=True)


def fail_interrupted(db: Session, project_id: uuid.UUID | None = None) -> int:
    """Uzavře nedokončené analýzy, které už žádný proces nepočítá. Vrátí jejich počet."""
    query = select(Analysis.id).where(Analysis.status.in_(ACTIVE_STATUSES))
    if project_id is not None:
        query = query.where(Analysis.project_id == project_id)
    count = 0
    for analysis_id in db.scalars(query).all():
        # Zámek jde získat, jen když analýzu nikdo nepočítá. Uvolní se koncem transakce.
        if db.scalar(select(func.pg_try_advisory_xact_lock(lock_key(analysis_id)))):
            _finish(db, analysis_id, error_code=ERROR_INTERRUPTED)
            logger.warning("Analýza %s byla přerušena restartem serveru", analysis_id)
            count += 1
    return count


def recover_interrupted_analyses(session_factory: SessionFactory) -> None:
    """Úklid při startu serveru. Nedostupná databáze start nezastaví."""
    try:
        with session_factory() as db:
            fail_interrupted(db)
    except SQLAlchemyError:
        logger.exception("Přerušené analýzy se nepodařilo zkontrolovat")


# --- Vlákna -----------------------------------------------------------------------------


class AnalysisRunner:
    """Počítá analýzy ve vláknech tohoto procesu a drží na ně zámky."""

    def __init__(
        self,
        engine: Engine,
        session_factory: SessionFactory,
        max_parallel: int = MAX_PARALLEL_ANALYSES,
    ) -> None:
        self._engine = engine
        self._session_factory = session_factory
        self._slots = threading.Semaphore(max_parallel)
        # Všechny zámky drží jedno připojení, otevřené jen dokud nějaká analýza běží.
        self._guard = threading.Lock()
        self._connection: Connection | None = None
        self._locked: set[uuid.UUID] = set()

    def start(self, db: Session, project: Project, user_id: uuid.UUID) -> Analysis:
        """Založí analýzu, spustí ji ve vlákně a hned se vrátí (chyby viz create_analysis)."""
        analysis_id = uuid.uuid4()
        # Zámek musí být dřív než záznam, jinak by ho souběžný požadavek mohl považovat
        # za přerušenou analýzu.
        self._lock(analysis_id)
        try:
            analysis = create_analysis(db, project, user_id, analysis_id)
            # daemon: běžící analýza nezdrží vypnutí serveru, po startu se označí za přerušenou.
            threading.Thread(
                target=self._work, args=(analysis_id,), name=f"analyza-{analysis_id}", daemon=True
            ).start()
        except BaseException:
            self._unlock(analysis_id)
            raise
        return analysis

    def _work(self, analysis_id: uuid.UUID) -> None:
        try:
            with self._slots:
                run_analysis(analysis_id, self._session_factory)
        finally:
            self._unlock(analysis_id)

    def _lock(self, analysis_id: uuid.UUID) -> None:
        with self._guard:
            self._locked.add(analysis_id)
            try:
                if self._connection is not None:
                    self._acquire(self._connection, {analysis_id})
                    return
            except SQLAlchemyError:
                # Spojení spadlo a databáze uvolnila všechny zámky – na novém se získají znovu.
                logger.warning("Připojení se zámky analýz spadlo, otevírá se nové")
                self._close_connection(broken=True)
            try:
                self._connection = self._engine.connect().execution_options(
                    isolation_level="AUTOCOMMIT"
                )
                self._acquire(self._connection, self._locked)
            except SQLAlchemyError:
                self._locked.discard(analysis_id)
                self._close_connection(broken=True)
                raise

    def _unlock(self, analysis_id: uuid.UUID) -> None:
        with self._guard:
            self._locked.discard(analysis_id)
            if self._connection is None:
                return
            try:
                self._connection.execute(
                    text("SELECT pg_advisory_unlock(:key)"), {"key": lock_key(analysis_id)}
                )
            except SQLAlchemyError:
                logger.warning("Zámek analýzy %s se nepodařilo uvolnit", analysis_id)
                self._close_connection(broken=True)
            if not self._locked:
                self._close_connection()

    @staticmethod
    def _acquire(connection: Connection, analysis_ids: set[uuid.UUID]) -> None:
        for analysis_id in analysis_ids:
            connection.execute(
                text("SELECT pg_advisory_lock(:key)"), {"key": lock_key(analysis_id)}
            )

    def _close_connection(self, broken: bool = False) -> None:
        if self._connection is None:
            return
        if broken:
            # Zahodí připojení, aby se nevrátilo mezi ostatní i s případnými zámky.
            self._connection.invalidate()
        self._connection.close()
        self._connection = None
