"""Unit tests for settings, cryptography, passwords and token handling."""

from __future__ import annotations

import uuid

import jwt
import pytest

import app.core.database as database
from app.core.config import Settings
from app.core.crypto import KeyRing
from app.core.errors import AppError
from app.core.security import create_token, decode_token, hash_password, verify_password
from app.services.auth_service import LoginRateLimiter


def test_settings_parses_lists() -> None:
    settings = Settings(
        cors_origins="http://a.test, http://b.test",
        target_host_allowlist="10.0.0.0/8, demo-postgres",
        target_host_denylist="169.254.169.254",
    )
    assert settings.origins == ["http://a.test", "http://b.test"]
    assert settings.host_is_denied("169.254.169.254") is True
    assert settings.host_is_denied("10.1.2.3") is False
    assert settings.host_is_denied("8.8.8.8") is True


def test_settings_reject_wildcard_cors() -> None:
    with pytest.raises(ValueError):
        Settings(cors_origins="*")


def test_settings_require_production_secrets() -> None:
    with pytest.raises(ValueError):
        Settings(environment="prod", jwt_secret="dev-only-secret", fernet_keys="")


def test_settings_reads_sentinel_fernet_keys_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SENTINEL_FERNET_KEYS", "dev-local:key")
    assert Settings().fernet_keyring == [("dev-local", "key")]


@pytest.mark.parametrize(
    ("database_url", "expects_search_path"),
    [
        ("postgresql+psycopg://u:p@localhost/db", True),
        ("sqlite+aiosqlite:///test.db", False),
    ],
)
def test_configure_database_sets_postgres_search_path(
    monkeypatch: pytest.MonkeyPatch, database_url: str, expects_search_path: bool
) -> None:
    captured: dict[str, object] = {}

    def fake_create_engine(url: str, **kwargs: object) -> object:
        captured["url"] = url
        captured["kwargs"] = kwargs
        return object()

    monkeypatch.setattr(database, "create_async_engine", fake_create_engine)
    monkeypatch.setattr(database, "async_sessionmaker", lambda _engine, **_kwargs: object())
    monkeypatch.setattr(database, "_engine", None)
    monkeypatch.setattr(database, "_session_factory", None)

    database.configure_database(Settings(database_url=database_url))

    assert captured["url"] == database_url
    kwargs = captured["kwargs"]
    assert isinstance(kwargs, dict)
    if expects_search_path:
        assert kwargs["connect_args"] == {"options": "-csearch_path=app"}
    else:
        assert "connect_args" not in kwargs


def test_fernet_envelope_roundtrip_and_rotation() -> None:
    from cryptography.fernet import Fernet

    key1 = Fernet.generate_key().decode()
    key2 = Fernet.generate_key().decode()
    old = Settings(fernet_keys=f"v1:{key1}")
    new = Settings(fernet_keys=f"v2:{key2},v1:{key1}")
    envelope = KeyRing(old).encrypt("s3cret")
    assert "s3cret" not in str(envelope)
    assert KeyRing(new).decrypt(envelope) == "s3cret"
    with pytest.raises(AppError) as exc:
        KeyRing(Settings(fernet_keys=f"v3:{key2}")).decrypt(envelope)
    assert exc.value.code == "key_unavailable"


def test_password_hashing() -> None:
    hashed = hash_password("correct horse battery staple")
    assert hashed != "correct horse battery staple"
    assert verify_password("correct horse battery staple", hashed)
    assert not verify_password("wrong", hashed)
    assert not verify_password("wrong", "not-a-hash")


def test_jwt_roundtrip_and_type_enforcement() -> None:
    settings = Settings(jwt_secret="k" * 40)
    token, jti = create_token(str(uuid.uuid4()), "access", settings, roles=["admin"])
    claims = decode_token(token, settings, "access")
    assert claims["jti"] == jti
    assert claims["roles"] == ["admin"]
    with pytest.raises(AppError):
        decode_token(token, settings, "refresh")
    with pytest.raises(AppError):
        decode_token("garbage", settings, "access")
    forged = jwt.encode({"sub": "x", "type": "access"}, "wrong", algorithm="HS256")
    with pytest.raises(AppError):
        decode_token(forged, settings, "access")


def test_login_rate_limiter() -> None:
    limiter = LoginRateLimiter(max_attempts=2, window_seconds=60)
    limiter.check("a")
    limiter.record_failure("a")
    limiter.record_failure("a")
    with pytest.raises(AppError) as exc:
        limiter.check("a")
    assert exc.value.status == 429
    limiter.clear("a")
    limiter.check("a")
