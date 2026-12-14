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
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Connection, Engine, func, select, text, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError, ConflictError
from app.modules.ai.client import AiNotConfiguredError, AiOutputError, AiUsage, create_ai_client
from app.modules.ai.context import AiContext, build_context
from app.modules.ai.models import ACTIVE_STATUSES, Analysis
from app.modules.ai.prompts import PROMPT_VERSION, SYSTEM_PROMPT
from app.modules.ai.schemas import AnalysisResult
from app.modules.projects.models import Project

logger = logging.getLogger("app.ai")

# Kolik analýz smí jeden proces počítat najednou, další čekají ve stavu pending.
MAX_PARALLEL_ANALYSES = 3

ERROR_INTERRUPTED = "analysis_interrupted"
ERROR_PROJECT_DELETED = "project_deleted"
ERROR_INTERNAL = "internal_error"

SessionFactory = Callable[[], Session]


class AnalysisAlreadyRunningError(ConflictError):
    code = "analysis_already_running"
    message = "Analýza tohoto projektu už probíhá."


class RepositoryEmptyError(AppError):
    status_code = 422
    code = "repository_empty"
    message = "Repozitář je prázdný, není co analyzovat."


# --- Založení ---------------------------------------------------------------------------


def create_analysis(
    db: Session, project: Project, user_id: uuid.UUID, analysis_id: uuid.UUID | None = None
) -> Analysis:
    """Založí analýzu ve stavu pending. Spouští se přes AnalysisRunner.start.

    Chyby: 503 AI není zapnutá, 422 prázdný repozitář, 409 analýza projektu už běží.
    """
    settings = get_settings()
    if not settings.ai_available:
        raise AiNotConfiguredError()
    if not project.file_tree and not project.key_files:
        raise RepositoryEmptyError()

    # Analýza přerušená pádem jiného procesu nesmí projekt navždy zablokovat.
    fail_interrupted(db, project.id)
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
        raise
    db.refresh(analysis)
    return analysis


# --- Průběh -----------------------------------------------------------------------------


def _start(db: Session, analysis_id: uuid.UUID) -> AiContext | None:
    """Převede analýzu do stavu running a připraví vstup. None = není co počítat."""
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
    db.commit()
    return context


def _finish(
    db: Session,
    analysis_id: uuid.UUID,
    *,
    error_code: str | None = None,
    result: dict[str, Any] | None = None,
    model: str | None = None,
    usage: AiUsage | None = None,
) -> None:
    """Uloží konec analýzy. Už ukončenou analýzu nepřepíše."""
    usage = usage or AiUsage()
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
    db.execute(
        update(Analysis)
        .where(Analysis.id == analysis_id, Analysis.status.in_(ACTIVE_STATUSES))
        .values(**values)
        .execution_options(synchronize_session=False)
    )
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
            context = _start(db, analysis_id)
        if context is None:
            return
        with create_ai_client() as client:
            answer = client.generate(
                system=SYSTEM_PROMPT, prompt=context.prompt, schema=AnalysisResult
            )
        result = answer.output.model_dump(mode="json") | {"input_notes": _input_notes(context)}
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
        # Databáze je nedostupná – analýzu uzavře fail_interrupted, až zase poběží.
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
        # Zámek jde získat, jen když ho nedrží jiný proces. Uvolní se koncem transakce.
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
