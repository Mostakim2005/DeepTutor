"""Pentagram ecosystem extension — isolated fork façade.

All Pentagram integration logic (Phases 1–4: registry discovery, loopback-first
binding, Bearer token boundary, RAG Manager connected KB, live Obsidian
transport, loopback MCP wiring, provider presets, CLI discovery/output, doctor
peer probes, FSRS scheduler, and server-side AnkiConnect proxy) lives under
``deeptutor.extensions.pentagram`` so upstream merges only encounter thin
one-line ``# [FORK-HOOK: pentagram]`` seams.
"""

from __future__ import annotations

from deeptutor.extensions.pentagram.anki_proxy import (
    DEFAULT_ANKI_BRIDGE_URL,
    DEFAULT_ANKI_CONNECT_URL,
    AnkiConnectClient,
    AnkiPentagramBridgeClient,
    build_deeptutor_backlink,
    build_xref_id,
    export_practice_engine_bank,
    mount_pentagram_anki_routes,
    normalize_anki_mathjax,
    render_offline_anki_tsv,
    sync_anki_lapses,
)
from deeptutor.extensions.pentagram.auth import (
    PentagramBearerMiddleware,
    install_pentagram_auth,
    is_valid_loopback_host,
    is_valid_loopback_origin,
    verify_pentagram_bearer,
)
from deeptutor.extensions.pentagram.cli_discovery import (
    discover_system_cli_binary,
    list_discovered_cli_anything_binaries,
)
from deeptutor.extensions.pentagram.cli_output import (
    EXIT_OK,
    EXIT_RUNTIME_ERROR,
    EXIT_UNREACHABLE,
    EXIT_VALIDATION_ERROR,
    emit_cli_result,
    format_cli_envelope,
    resolve_output_format,
)
from deeptutor.extensions.pentagram.doctor_peers import (
    build_pentagram_doctor_checks,
    probe_pentagram_peers,
)
from deeptutor.extensions.pentagram.fsrs_scheduler import (
    replay_review_events,
    schedule_fsrs,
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
from deeptutor.extensions.pentagram.providers import (
    DEFAULT_CLIPROXYAPI_BASE,
    DEFAULT_OLLAMA_EMBED_URL,
    build_cliproxyapi_provider_spec,
    get_cliproxyapi_base_url,
    normalize_ollama_url,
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
from deeptutor.extensions.pentagram.snapshots import (
    StudySnapshotStore,
    create_pentagram_snapshot_router,
    mount_pentagram_snapshot_routes,
    parse_snapshot_markdown,
)

__all__ = [
    "AnkiConnectClient",
    "AnkiPentagramBridgeClient",
    "DEFAULT_ANKI_BRIDGE_URL",
    "DEFAULT_ANKI_CONNECT_URL",
    "DEFAULT_CLIPROXYAPI_BASE",
    "DEFAULT_LOOPBACK_HOST",
    "DEFAULT_OLLAMA_EMBED_URL",
    "EXIT_OK",
    "EXIT_RUNTIME_ERROR",
    "EXIT_UNREACHABLE",
    "EXIT_VALIDATION_ERROR",
    "PentagramBearerMiddleware",
    "RAG_MANAGER_KB_TYPE",
    "RAG_MANAGER_PROVIDER",
    "RagManagerPipeline",
    "StudySnapshotStore",
    "build_cliproxyapi_provider_spec",
    "build_deeptutor_backlink",
    "build_pentagram_doctor_checks",
    "build_pentagram_mcp_specs",
    "build_xref_id",
    "create_pentagram_snapshot_router",
    "describe_rag_manager_pipeline",
    "discover_system_cli_binary",
    "emit_cli_result",
    "export_practice_engine_bank",
    "format_cli_envelope",
    "get_app_entry",
    "get_cliproxyapi_base_url",
    "get_pentagram_token",
    "get_registry_path",
    "get_secrets_path",
    "get_service_entry",
    "get_service_url",
    "install_pentagram_auth",
    "is_lan_allowed",
    "is_valid_loopback_host",
    "is_valid_loopback_origin",
    "list_discovered_cli_anything_binaries",
    "load_ecosystem_registry",
    "merge_pentagram_mcp_servers",
    "mount_pentagram_anki_routes",
    "mount_pentagram_snapshot_routes",
    "normalize_anki_mathjax",
    "normalize_ollama_url",
    "parse_snapshot_markdown",
    "probe_pentagram_peers",
    "render_offline_anki_tsv",
    "replay_review_events",
    "resolve_bind_host",
    "resolve_output_format",
    "resolve_paradee_dir",
    "resolve_runner_host",
    "schedule_fsrs",
    "sync_anki_lapses",
    "try_live_read",
    "try_live_search",
    "verify_pentagram_bearer",
]
