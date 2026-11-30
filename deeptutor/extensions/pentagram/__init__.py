"""Pentagram ecosystem extension — isolated fork façade.

All Pentagram integration logic (registry discovery, loopback-first binding,
Bearer token boundary, and future RAG Manager / Obsidian / Anki bridges) lives
under ``deeptutor.extensions.pentagram`` so upstream merges only encounter thin
one-line ``# [FORK-HOOK: pentagram]`` seams.
"""

from __future__ import annotations

from deeptutor.extensions.pentagram.auth import (
    PentagramBearerMiddleware,
    install_pentagram_auth,
    verify_pentagram_bearer,
)
from deeptutor.extensions.pentagram.network import (
    DEFAULT_LOOPBACK_HOST,
    is_lan_allowed,
    resolve_bind_host,
    resolve_runner_host,
)
from deeptutor.extensions.pentagram.registry import (
    get_app_entry,
    get_pentagram_token,
    get_registry_path,
    get_secrets_path,
    get_service_entry,
    get_service_url,
    load_ecosystem_registry,
    resolve_paradee_dir,
)

__all__ = [
    "DEFAULT_LOOPBACK_HOST",
    "PentagramBearerMiddleware",
    "get_app_entry",
    "get_pentagram_token",
    "get_registry_path",
    "get_secrets_path",
    "get_service_entry",
    "get_service_url",
    "install_pentagram_auth",
    "is_lan_allowed",
    "load_ecosystem_registry",
    "resolve_bind_host",
    "resolve_paradee_dir",
    "resolve_runner_host",
    "verify_pentagram_bearer",
]
