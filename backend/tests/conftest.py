"""Shared test fixtures using an in-memory SQLite metadata database."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from app.api.deps import get_task_queue
from app.core.config import Settings, get_settings
from app.core.database import get_session
from app.main import app
from app.models import Base


class RecordingQueue:
    """In-memory ARQ queue that records enqueued jobs."""

    def __init__(self) -> None:
        self.jobs: list[tuple[str, tuple[object, ...]]] = []

    async def enqueue_job(self, name: str, *args: object) -> object:
        self.jobs.append((name, args))
        return object()


TEST_SETTINGS = Settings(
    environment="test",
    database_url="sqlite+aiosqlite:///:memory:",
    jwt_secret="test-secret-with-at-least-thirty-two-characters",
    cors_origins="http://localhost:5173",
    target_host_allowlist="127.0.0.1,demo-postgres,demo-mysql",
)


@pytest.fixture(autouse=True)
def reset_rate_limiter() -> None:
    """Keep the process-wide login limiter isolated between tests."""
    from app.services.auth_service import login_rate_limiter

    login_rate_limiter._attempts.clear()


@pytest.fixture
async def engine() -> AsyncGenerator[AsyncEngine, None]:
    """Create a fresh in-memory engine with all tables."""
    instance = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with instance.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    yield instance
    await instance.dispose()


@pytest.fixture
async def session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Return a session factory bound to the test engine."""
    return async_sessionmaker(engine, expire_on_commit=False)


@pytest.fixture
def task_queue() -> RecordingQueue:
    """Return an isolated in-memory task queue."""
    return RecordingQueue()


@pytest.fixture
async def client(
    session_factory: async_sessionmaker[AsyncSession],
    tmp_path: Path,
    task_queue: RecordingQueue,
) -> AsyncGenerator[AsyncClient, None]:
    """HTTP client with overridden settings and database session."""
    reports_dir = tmp_path / "reports"
    reports_dir.mkdir(exist_ok=True)
    test_settings = TEST_SETTINGS.model_copy(update={"reports_dir": str(reports_dir)})

    async def override_session() -> AsyncGenerator[AsyncSession, None]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_task_queue] = lambda: task_queue
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client
    app.dependency_overrides.clear()
