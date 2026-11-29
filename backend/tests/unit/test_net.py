"""Tests for SSRF-safe host validation."""

from __future__ import annotations

import pytest

from app.core.config import Settings
from app.core.errors import AppError
from app.core.net import validate_target_host


@pytest.mark.asyncio
async def test_localhost_requires_explicit_allow() -> None:
    settings = Settings(target_host_allowlist="", target_host_denylist="")
    with pytest.raises(AppError) as exc:
        await validate_target_host("127.0.0.1", settings)
    assert exc.value.code == "host_not_allowed"


@pytest.mark.asyncio
async def test_explicitly_allowed_loopback() -> None:
    settings = Settings(target_host_allowlist="127.0.0.1", target_host_denylist="")
    result = await validate_target_host("127.0.0.1", settings)
    assert result.addresses == ("127.0.0.1",)


@pytest.mark.asyncio
async def test_denylist_wins_over_allowlist() -> None:
    settings = Settings(target_host_allowlist="0.0.0.0/0", target_host_denylist="127.0.0.1")
    with pytest.raises(AppError):
        await validate_target_host("127.0.0.1", settings)


@pytest.mark.asyncio
async def test_invalid_and_unresolvable_hosts() -> None:
    settings = Settings(target_host_allowlist="", target_host_denylist="")
    with pytest.raises(AppError) as exc:
        await validate_target_host("bad host name", settings)
    assert exc.value.code == "invalid_host"
    with pytest.raises(AppError) as exc:
        await validate_target_host("does-not-exist.invalid", settings)
    assert exc.value.code == "dns_resolution_failed"
