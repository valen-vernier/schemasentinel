"""Versioned Fernet encryption for target-database credentials."""

from __future__ import annotations

from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import Settings
from app.core.errors import AppError

ENVELOPE_VERSION = 1


class KeyRing:
    """Holds active and previous Fernet keys indexed by key id."""

    def __init__(self, settings: Settings) -> None:
        pairs = settings.fernet_keyring
        if not pairs:
            kid, key = "dev", Fernet.generate_key().decode("ascii")
            pairs = [(kid, key)]
        self.active_kid, _active_key = pairs[0]
        self._keys: dict[str, Fernet] = {kid: Fernet(key.encode("ascii")) for kid, key in pairs}

    def encrypt(self, plaintext: str) -> dict[str, Any]:
        """Encrypt a secret into a versioned envelope dictionary."""
        token = self._keys[self.active_kid].encrypt(plaintext.encode("utf-8")).decode("ascii")
        return {"v": ENVELOPE_VERSION, "kid": self.active_kid, "data": token}

    def decrypt(self, envelope: dict[str, Any]) -> str:
        """Decrypt an envelope, trying the embedded key id first."""
        if envelope.get("v") != ENVELOPE_VERSION or not isinstance(envelope.get("data"), str):
            raise AppError(400, "invalid_secret", "Stored credential envelope is malformed.")
        kid = str(envelope.get("kid", ""))
        ordered = [kid] + [key for key in self._keys if key != kid]
        for candidate in ordered:
            fernet = self._keys.get(candidate)
            if fernet is None:
                continue
            try:
                return fernet.decrypt(envelope["data"].encode("ascii")).decode("utf-8")
            except (InvalidToken, ValueError):
                continue
        raise AppError(409, "key_unavailable", "No configured key can decrypt this credential.")


_keyrings: dict[int, KeyRing] = {}


def get_keyring(settings: Settings) -> KeyRing:
    """Return a per-settings singleton key ring (dev keys must stay stable)."""
    key = id(settings)
    if key not in _keyrings:
        _keyrings[key] = KeyRing(settings)
    return _keyrings[key]
