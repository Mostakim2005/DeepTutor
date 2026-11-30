"""Loopback-first bind host resolution for Pentagram services.

Defaults every DeepTutor listener to ``127.0.0.1`` so unauthenticated local
APIs are never accidentally exposed to the LAN. Users who explicitly want LAN
access can pass an explicit host, ``--allow-lan``, or set
``DEEPTUTOR_ALLOW_LAN=1`` / ``DEEPTUTOR_BIND_HOST=0.0.0.0``.
"""

from __future__ import annotations

import os

DEFAULT_LOOPBACK_HOST = "127.0.0.1"
LAN_BIND_HOST = "0.0.0.0"

_TRUTHY = frozenset({"1", "true", "yes", "on"})


def is_lan_allowed() -> bool:
    """Return True when the user explicitly opted into LAN binding via env."""
    return os.environ.get("DEEPTUTOR_ALLOW_LAN", "").strip().lower() in _TRUTHY


def resolve_bind_host(
    explicit_host: str | None = None,
    *,
    allow_lan: bool = False,
) -> str:
    """Resolve the bind host, defaulting safely to ``127.0.0.1``."""
    if explicit_host and explicit_host.strip():
        return explicit_host.strip()

    env_host = os.environ.get("DEEPTUTOR_BIND_HOST", "").strip()
    if env_host:
        return env_host

    if allow_lan or is_lan_allowed():
        return LAN_BIND_HOST

    return DEFAULT_LOOPBACK_HOST


def resolve_runner_host() -> str:
    """Resolve the sandbox runner bind host (defaults to ``127.0.0.1``)."""
    runner_host = os.environ.get("RUNNER_HOST", "").strip()
    if runner_host:
        return runner_host
    if is_lan_allowed():
        return LAN_BIND_HOST
    return DEFAULT_LOOPBACK_HOST
