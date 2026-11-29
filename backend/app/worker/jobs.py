"""ARQ worker configuration and scan job entry point."""

from __future__ import annotations

import uuid
from typing import cast

from arq import cron
from arq.connections import RedisSettings
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, get_settings
from app.core.crypto import get_keyring
from app.core.database import get_engine
from app.core.logging import get_logger
from app.services.scan_service import ScanService

logger = get_logger("schemasentinel.worker")
settings = get_settings()


async def startup(ctx: dict[str, object]) -> None:
    """Initialize worker-wide dependencies."""
    ctx["settings"] = settings
    ctx["session_factory"] = async_sessionmaker(get_engine(), expire_on_commit=False, autoflush=False)


async def shutdown(_ctx: dict[str, object]) -> None:
    """Release worker resources."""


async def run_scan(ctx: dict[str, object], scan_id: str) -> None:
    """Execute one queued scan in an isolated metadata session."""
    factory = cast(
        "async_sessionmaker[AsyncSession]",
        ctx.get("session_factory") or async_sessionmaker(get_engine(), expire_on_commit=False, autoflush=False),
    )
    worker_settings = ctx.get("settings")
    if not isinstance(worker_settings, Settings):
        worker_settings = settings
    async with factory() as session:
        service = ScanService(session, worker_settings, get_keyring(worker_settings))
    await service.execute(uuid.UUID(scan_id), factory)
    logger.info("scan_job_complete", extra={"scan_id": scan_id})


async def heartbeat(_ctx: dict[str, object]) -> None:
    """Periodic no-op used to keep the worker alive."""


class WorkerSettings:
    """ARQ worker settings."""

    functions: list = [run_scan]
    cron_jobs: list = [cron(heartbeat, hour=0, minute=0)]  # type: ignore[arg-type]
    on_startup = startup
    on_shutdown = shutdown
    redis_settings = RedisSettings.from_dsn(settings.redis_url)
    max_jobs = 4
