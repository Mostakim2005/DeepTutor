"""Pentagram ecosystem extension — isolated fork façade.

All Pentagram integration logic (registry discovery, loopback-first binding,
Bearer token boundary, RAG Manager connected KB, live Obsidian transport, and
loopback MCP wiring) lives under ``deeptutor.extensions.pentagram`` so upstream
merges only encounter thin one-line ``# [FORK-HOOK: pentagram]`` seams.
"""

from __future__ import annotations

from deeptutor.extensions.pentagram.auth import (
    PentagramBearerMiddleware,
    install_pentagram_auth,
    verify_pentagram_bearer,
)
from deeptutor.extensions.pentagram.mcp_config import (
    build_pentagram_mcp_specs,
    merge_pentagram_mcp_servers,
)
from deeptutor.extensions.pentagram.network import (
    DEFAULT_LOOPBACK_HOST,
    is_lan_allowed,
    resolve_bind_host,
    resolve_runner_host,
)
from deeptutor.extensions.pentagram.obsidian_live import (
    try_live_read,
    try_live_search,
)
from deeptutor.extensions.pentagram.rag_manager import (
    RAG_MANAGER_KB_TYPE,
    RAG_MANAGER_PROVIDER,
    RagManagerPipeline,
    describe_rag_manager_pipeline,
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
    "RAG_MANAGER_KB_TYPE",
    "RAG_MANAGER_PROVIDER",
    "RagManagerPipeline",
    "build_pentagram_mcp_specs",
    "describe_rag_manager_pipeline",
    "get_app_entry",
    "get_pentagram_token",
    "get_registry_path",
    "get_secrets_path",
    "get_service_entry",
    "get_service_url",
    "install_pentagram_auth",
    "is_lan_allowed",
    "load_ecosystem_registry",
    "merge_pentagram_mcp_servers",
    "resolve_bind_host",
    "resolve_paradee_dir",
    "resolve_runner_host",
    "try_live_read",
    "try_live_search",
    "verify_pentagram_bearer",
]
