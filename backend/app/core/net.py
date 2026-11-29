"""SSRF-safe validation of target database hosts."""

from __future__ import annotations

import asyncio
import ipaddress
import socket
from dataclasses import dataclass

from app.core.config import Settings
from app.core.errors import AppError


@dataclass(frozen=True)
class ValidatedHost:
    """A host that passed policy checks."""

    hostname: str
    addresses: tuple[str, ...]


async def validate_target_host(hostname: str, settings: Settings) -> ValidatedHost:
    """Resolve *hostname* and reject loopback/link-local/private addresses per policy.

    Resolution happens before connecting so DNS names cannot point at internal networks that
    the configured policy forbids. Re-resolution at connect time is a residual risk documented
    in ``docs/SECURITY.md``.
    """
    host = hostname.strip()
    if not host or len(host) > 253 or " " in host:
        raise AppError(400, "invalid_host", "The target host is invalid.")
    try:
        infos = await asyncio.to_thread(socket.getaddrinfo, host, None)
    except socket.gaierror as exc:
        raise AppError(400, "dns_resolution_failed", "The target host could not be resolved.") from exc
    addresses = tuple(sorted({str(ipaddress.ip_address(info[4][0])) for info in infos}))
    if not addresses:
        raise AppError(400, "dns_resolution_failed", "The target host has no addresses.")
    for address in addresses:
        ip = ipaddress.ip_address(address)
        if settings.host_is_denied(address):
            raise AppError(403, "host_not_allowed", "The target host is denied by policy.")
        if (ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved) and not (
            _explicitly_allowed(address, settings)
        ):
            raise AppError(403, "host_not_allowed", "Private or special hosts must be explicitly allowed.")
    return ValidatedHost(hostname=host, addresses=addresses)


def _explicitly_allowed(address: str, settings: Settings) -> bool:
    """Return whether an address appears in the configured allow list."""
    ip = ipaddress.ip_address(address)
    for entry in settings.allowed_networks:
        if "/" in entry:
            if ip in ipaddress.ip_network(entry, strict=False):
                return True
        elif str(ip) == entry:
            return True
    return False
