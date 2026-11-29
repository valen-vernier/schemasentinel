"""Background job worker configuration (job implementations arrive in Phase 6)."""

from __future__ import annotations

from arq import cron
from arq.connections import RedisSettings

from app.core.config import get_settings

settings = get_settings()


async def startup(ctx: dict[str, object]) -> None:
    """Worker startup hook."""
    ctx["settings"] = settings


async def shutdown(ctx: dict[str, object]) -> None:
    """Worker shutdown hook."""


class WorkerSettings:
    """ARQ worker settings."""

    functions: list = []
    cron_jobs: list = [cron(startup, hour=0, minute=0)]  # no-op heartbeat until Phase 6
    on_startup = startup
    on_shutdown = shutdown
    redis_settings = RedisSettings.from_dsn(settings.redis_url)
    max_jobs = 4
