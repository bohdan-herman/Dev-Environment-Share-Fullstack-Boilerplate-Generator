"""Automatická aktualizace projektů z GitHubu (plánovač na serveru).

Plánovač běží jako úloha v procesu backendu: každých několik minut se probudí a znovu
načte projekty, které se neaktualizovaly déle než AUTO_SYNC_INTERVAL_MINUTES (nejstarší
první, nejvýše AUTO_SYNC_BATCH_SIZE najednou). Zátěž se tak rozloží v čase a nepřekročí
limit požadavků na GitHub.

Když běží víc procesů backendu, kolo provede vždy jen jeden – drží zámek v PostgreSQL
(pg_try_advisory_lock). Ručně lze jedno kolo spustit skriptem scripts/auto_sync.py.
"""

import asyncio
import logging
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager, nullcontext
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import Engine, and_, exists, or_, select, text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.modules.oauth.models import OAuthAccount
from app.modules.projects.github_client import (
    GitHubClient,
    GitHubRateLimitError,
    GitHubTokenRejectedError,
    GitHubUnavailableError,
)
from app.modules.projects.models import Project
from app.modules.projects.service import refresh_project

logger = logging.getLogger("app.projects.auto_sync")

# Číslo zámku v PostgreSQL (libovolné, ale v aplikaci jedinečné).
LOCK_ID = 73_400_31
# Plánovač se probouzí nejvýše po 10 minutách (u krátkých intervalů častěji).
WAKE_UP_SECONDS = 10 * 60
# Prodleva po startu serveru, než proběhne první kolo.
FIRST_RUN_DELAY_SECONDS = 60


@dataclass
class AutoSyncReport:
    """Výsledek jednoho kola."""

    checked: int = 0
    updated: int = 0
    failed: int = 0
    # Kolo skončilo dřív – GitHub omezil požadavky nebo je nedostupný.
    interrupted: bool = False


def wake_up_seconds(settings: Settings) -> int:
    """Jak často se plánovač probouzí: polovina nejkratšího intervalu, nejvýše 10 minut."""
    shortest = min(
        settings.auto_sync_interval_minutes,
        settings.auto_sync_connected_interval_minutes,
        WAKE_UP_SECONDS // 60,
    )
    return max(30, shortest * 60 // 2)


# Autor projektu má připojený GitHub (uložený token).
OWNER_HAS_GITHUB = exists().where(
    OAuthAccount.user_id == Project.owner_id,
    OAuthAccount.provider == "github",
    OAuthAccount.access_token_encrypted.is_not(None),
)


def stale_projects(
    db: Session,
    older_than: datetime,
    limit: int,
    connected_older_than: datetime | None = None,
) -> list[Project]:
    """Projekty k aktualizaci – nejstarší první.

    Obecně ty, které se naposledy načetly před `older_than`; projekty autorů s připojeným
    GitHubem už před `connected_older_than` (kratší interval).
    """
    condition = Project.synced_at < older_than
    if connected_older_than is not None:
        condition = or_(condition, and_(OWNER_HAS_GITHUB, Project.synced_at < connected_older_than))
    return list(
        db.scalars(
            select(Project).where(condition).order_by(Project.synced_at, Project.id).limit(limit)
        )
    )


ClientFor = Callable[[Project], AbstractContextManager[GitHubClient]]


def sync_stale_projects(
    db: Session,
    github: GitHubClient | ClientFor,
    *,
    interval: timedelta,
    batch_size: int,
    now: datetime | None = None,
    connected_interval: timedelta | None = None,
) -> AutoSyncReport:
    """Jedno kolo automatické aktualizace.

    github je klient pro všechny projekty, nebo funkce, která pro projekt vrátí klienta
    (s tokenem autora, má-li připojený GitHub – aktualizace pak jde z jeho limitu).
    """
    client_for: ClientFor = github if callable(github) else (lambda _: nullcontext(github))
    now = now or datetime.now(UTC)
    report = AutoSyncReport()
    connected_older_than = now - connected_interval if connected_interval else None
    for project in stale_projects(db, now - interval, batch_size, connected_older_than):
        project_id, owner_id, name = project.id, project.owner_id, project.full_name
        try:
            with client_for(project) as client:
                changed = refresh_project(db, client, project)
        except GitHubTokenRejectedError:
            # Autor zrušil přístup – odpojíme jeho GitHub, příště se použije sdílený limit.
            db.rollback()
            from app.modules.github_account.service import disconnect

            disconnect(db, owner_id)
            logger.info("Token GitHubu autora projektu %s už neplatí – odpojen", name)
            continue
        except (GitHubRateLimitError, GitHubUnavailableError) as exc:
            # Problém GitHubu, ne projektu – zbytek počká na další kolo.
            db.rollback()
            report.interrupted = True
            logger.warning("Automatická aktualizace přerušena: %s", exc.message)
            break
        except AppError as exc:
            # Repozitář nebo větev už neexistuje – chybu uložíme a projekt zkusíme až po
            # dalším intervalu (jinak by se zkoušel v každém kole znovu).
            db.rollback()
            failed = db.get(Project, project_id)
            if failed is not None:
                failed.sync_error = exc.message[:255]
                failed.synced_at = now
                db.commit()
            report.checked += 1
            report.failed += 1
            logger.info("Projekt %s se nepodařilo aktualizovat: %s", name, exc.message)
        else:
            report.checked += 1
            report.updated += int(changed)
    return report


def run_auto_sync_once(
    settings: Settings, engine: Engine, github: GitHubClient | None = None
) -> AutoSyncReport | None:
    """Jedno kolo. Vrátí None, pokud právě běží kolo v jiném procesu.

    Bez zadaného klienta se pro každý projekt použije token jeho autora (připojený GitHub),
    jinak sdílený limit serveru.
    """
    from app.modules.github_account.service import github_client_for

    with engine.connect() as lock_connection:
        locked = lock_connection.scalar(text("SELECT pg_try_advisory_lock(:id)"), {"id": LOCK_ID})
        if not locked:
            return None
        try:
            with Session(bind=engine, expire_on_commit=False) as db:

                @contextmanager
                def owner_client(project: Project) -> Iterator[GitHubClient]:
                    with github_client_for(db, project.owner_id) as client:
                        yield client

                return sync_stale_projects(
                    db,
                    github if github is not None else owner_client,
                    interval=timedelta(minutes=settings.auto_sync_interval_minutes),
                    batch_size=settings.auto_sync_batch_size,
                    connected_interval=timedelta(
                        minutes=settings.auto_sync_connected_interval_minutes
                    ),
                )
        finally:
            lock_connection.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": LOCK_ID})
            lock_connection.commit()


async def auto_sync_loop(settings: Settings, engine: Engine) -> None:
    """Nekonečná smyčka plánovače (spouští se při startu aplikace)."""
    wake_up = wake_up_seconds(settings)
    await asyncio.sleep(FIRST_RUN_DELAY_SECONDS)
    while True:
        try:
            # Synchronní práce s databází a GitHubem běží ve vlákně, aby neblokovala server.
            report = await asyncio.to_thread(run_auto_sync_once, settings, engine)
            if report and report.checked:
                logger.info(
                    "Automatická aktualizace: %d zkontrolováno, %d aktualizováno, %d chyb",
                    report.checked,
                    report.updated,
                    report.failed,
                )
        except Exception:
            logger.exception("Automatická aktualizace selhala")
        await asyncio.sleep(wake_up)
