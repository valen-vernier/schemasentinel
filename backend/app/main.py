"""FastAPI application entry point."""

from __future__ import annotations

import uuid
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.deps import close_task_queue
from app.api.v1 import api_router
from app.core.config import get_settings
from app.core.database import configure_database
from app.core.errors import (
    AppError,
    ProblemDetail,
    app_error_handler,
    problem_response,
    validation_error_handler,
)
from app.core.logging import configure_logging, get_logger

logger = get_logger("schemasentinel")


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    """Initialize process-wide services on startup."""
    settings = get_settings()
    configure_logging("DEBUG" if settings.debug else "INFO")
    configure_database(settings)
    logger.info("startup_complete", extra={"environment": settings.environment})
    yield
    await close_task_queue()
    logger.info("shutdown_complete")


app = FastAPI(
    title="SchemaSentinel API",
    version="1.0.0",
    description="Database health, quality and governance audits.",
    lifespan=lifespan,
)

settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Organization-Id"],
)

app.add_exception_handler(AppError, app_error_handler)
app.add_exception_handler(RequestValidationError, validation_error_handler)


@app.middleware("http")
async def request_id_middleware(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    """Attach a request id to responses and structured logs."""
    request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


@app.exception_handler(Exception)
async def unexpected_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    """Return a problem-details response for unexpected errors."""
    logger.exception("unhandled_error", extra={"error_type": type(exc).__name__})
    return problem_response(
        ProblemDetail(
            title="Internal server error",
            status=500,
            detail="An unexpected error occurred.",
            code="internal_error",
        )
    )


@app.get("/health", tags=["ops"])
async def health() -> dict[str, str]:
    """Liveness probe."""
    return {"status": "ok", "service": "schemasentinel"}


app.include_router(api_router)
