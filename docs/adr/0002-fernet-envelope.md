# ADR-0002: Fernet with envelope versioning for credentials

- Status: Accepted
- Date: 2026-11-29

## Context

Target database passwords must be stored reversibly but never in plaintext. Keys need rotation
without a maintenance window.

## Decision

Secrets are encrypted with Fernet using a versioned envelope:
`{"v": 1, "kid": <key-id>, "data": <fernet-token>}`. The active key and up to two previous keys
are supplied as `SENTINEL_FERNET_KEYS` (`kid:key,...`); decryption tries the embedded `kid` first.

## Consequences

Rotation is append-and-promote; re-encryption can happen lazily on connection update. Losing all
old keys makes affected connections unreadable, which is documented as an operational risk.
