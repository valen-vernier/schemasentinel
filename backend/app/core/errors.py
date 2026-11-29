"""Consistent RFC 7807-style problem details for HTTP errors."""

from __future__ import annotations

from typing import Any

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

PROBLEM_CONTENT_TYPE = "application/problem+json"


class ProblemDetail(BaseModel):
    """RFC 7807 problem details extended with a stable machine-readable code."""

    type: str = "about:blank"
    title: str
    status: int
    detail: str
    code: str
    instance: str | None = None
    errors: list[dict[str, Any]] = Field(default_factory=list)


class AppError(Exception):
    """Domain error mapped to a problem-details response."""

    def __init__(
        self,
        status: int,
        code: str,
        detail: str,
        *,
        title: str | None = None,
        errors: list[dict[str, Any]] | None = None,
    ) -> None:
        self.status = status
        self.code = code
        self.detail = detail
        self.title = title or code.replace("_", " ").title()
        self.errors = errors or []
        super().__init__(detail)


def problem_response(problem: ProblemDetail) -> JSONResponse:
    """Build a problem-details JSON response."""
    return JSONResponse(
        status_code=problem.status,
        content=problem.model_dump(mode="json"),
        media_type=PROBLEM_CONTENT_TYPE,
    )


async def app_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    """Handle :class:`AppError` instances."""
    assert isinstance(exc, AppError)
    return problem_response(
        ProblemDetail(
            title=exc.title,
            status=exc.status,
            detail=exc.detail,
            code=exc.code,
            errors=exc.errors,
        )
    )


async def validation_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    """Map FastAPI validation errors to problem details."""
    assert isinstance(exc, RequestValidationError)
    errors = [
        {"location": list(error["loc"]), "message": str(error["msg"]), "type": error["type"]}
        for error in exc.errors()
        if isinstance(error, dict)
    ]
    return problem_response(
        ProblemDetail(
            title="Validation failed",
            status=422,
            detail="The request contains invalid values.",
            code="validation_error",
            errors=errors,
        )
    )
