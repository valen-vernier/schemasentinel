"""Environment-based application settings."""

from __future__ import annotations

from functools import lru_cache
from ipaddress import ip_address, ip_network
from typing import Self

from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration loaded from environment variables or a local ``.env`` file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        populate_by_name=True,
    )

    environment: str = "dev"
    debug: bool = False
    database_url: str = "postgresql+psycopg://sentinel:sentinel@localhost:5432/sentinel"
    redis_url: str = "redis://localhost:6379/0"
    jwt_secret: str = "dev-only-secret-set-JWT_SECRET-in-production"
    access_token_minutes: int = 30
    refresh_token_days: int = 7
    fernet_keys: str = Field(
        default="",
        validation_alias=AliasChoices("SENTINEL_FERNET_KEYS", "fernet_keys"),
    )
    cors_origins: str = "http://localhost:5173"
    target_host_allowlist: str = ""
    target_host_denylist: str = "169.254.169.254"
    sample_row_limit: int = Field(default=100, ge=1, le=1000)
    statement_timeout_ms: int = Field(default=5000, ge=100)
    max_execution_time_ms: int = Field(default=5000, ge=100)
    alert_smtp_host: str = ""
    alert_smtp_port: int = 587
    alert_smtp_user: str = ""
    alert_smtp_password: str = ""
    reports_dir: str = "storage/reports"

    @field_validator("cors_origins")
    @classmethod
    def _reject_wildcard_origins(cls, value: str) -> str:
        """Prevent accidental wildcard CORS configuration."""
        if "*" in value:
            raise ValueError("CORS_ORIGINS must be explicit; wildcards are not allowed")
        return value

    @model_validator(mode="after")
    def _validate_production_secrets(self) -> Self:
        """Require explicit secrets when running in production."""
        if self.environment.lower() in {"prod", "production"}:
            if self.jwt_secret.startswith("dev-only") or len(self.jwt_secret) < 32:
                raise ValueError("JWT_SECRET must be a long random value in production")
            if not self.fernet_keys:
                raise ValueError("SENTINEL_FERNET_KEYS is required in production")
        return self

    @property
    def origins(self) -> list[str]:
        """CORS origins as a list."""
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def fernet_keyring(self) -> list[tuple[str, str]]:
        """Return ``(kid, key)`` pairs ordered with the active key first."""
        result: list[tuple[str, str]] = []
        for item in self.fernet_keys.split(","):
            item = item.strip()
            if not item:
                continue
            kid, separator, key = item.partition(":")
            if not separator or not kid or not key:
                raise ValueError("SENTINEL_FERNET_KEYS entries must be 'kid:base64-key'")
            result.append((kid.strip(), key.strip()))
        return result

    @property
    def allowed_networks(self) -> list[str]:
        """Hosts or CIDRs permitted as audit targets."""
        return [item.strip() for item in self.target_host_allowlist.split(",") if item.strip()]

    @property
    def denied_networks(self) -> list[str]:
        """Hosts or CIDRs explicitly denied as audit targets."""
        return [item.strip() for item in self.target_host_denylist.split(",") if item.strip()]

    def host_is_denied(self, host: str) -> bool:
        """Check a host against the deny list, then the optional allow list."""
        try:
            address = ip_address(host)
        except ValueError:
            address = None
        for entry in self.denied_networks:
            if address is not None and "/" in entry and address in ip_network(entry, strict=False):
                return True
            if host == entry or (address is not None and address == _safe_ip(entry)):
                return True
        if not self.allowed_networks:
            return False
        for entry in self.allowed_networks:
            if "/" in entry:
                if address is not None and address in ip_network(entry, strict=False):
                    return False
            elif host == entry or (address is not None and address == _safe_ip(entry)):
                return False
        return True


def _safe_ip(value: str) -> str | None:
    """Return a canonical IP string when *value* is an IP address."""
    try:
        return str(ip_address(value))
    except ValueError:
        return None


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the cached application settings instance."""
    return Settings()
