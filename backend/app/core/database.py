"""Metadata database engine, sessions and dependencies."""

from __future__ import annotations

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import Settings, get_settings

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def configure_database(settings: Settings) -> None:
    """Configure the process-wide metadata engine (called at startup)."""
    global _engine, _session_factory
    if settings.database_url.startswith("postgresql"):
        _engine = create_async_engine(
            settings.database_url,
            pool_pre_ping=True,
            future=True,
            connect_args={"options": "-csearch_path=app"},
        )
    else:
        _engine = create_async_engine(settings.database_url, pool_pre_ping=True, future=True)
    _session_factory = async_sessionmaker(_engine, expire_on_commit=False, autoflush=False)


def get_engine() -> AsyncEngine:
    """Return the configured engine, creating it lazily if needed."""
    if _engine is None:
        configure_database(get_settings())
    assert _engine is not None
    return _engine


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """Yield a metadata database session for a request."""
    if _session_factory is None:
        configure_database(get_settings())
    assert _session_factory is not None
    async with _session_factory() as session:
        yield session
