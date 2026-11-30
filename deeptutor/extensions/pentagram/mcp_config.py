"""Dynamic Pentagram loopback MCP server injection for deployment ``mcp.json``.

Reads ``obsidianAgentManager.mcp`` (:27125/mcp) and ``ragManager.mcp``
(:27130/mcp) from ``ecosystem-registry.json`` and injects Bearer headers from
``ecosystem-secrets.json`` in memory so credentials are never persisted in
plaintext inside DeepTutor's ``mcp.json``.
"""

from __future__ import annotations

import os
from typing import Any

from deeptutor.extensions.pentagram.registry import (
    REGISTRY_ENV_VAR,
    get_pentagram_token,
    get_registry_path,
    get_service_entry,
)

PENTAGRAM_MCP_ENV_VAR = "DEEPTUTOR_PENTAGRAM_MCP"
_DISABLE_VALUES = frozenset({"0", "false", "no", "off", "disabled"})

# (mcp_server_name, registry_service_key, secrets_token_key)
_PENTAGRAM_MCP_PEERS: tuple[tuple[str, str, str], ...] = (
    ("rag-manager", "ragManager", "ragManager"),
    ("obsidian-agent-manager", "obsidianAgentManager", "obsidianAgentManager"),
)


def _should_inject_mcp() -> bool:
    flag = os.environ.get(PENTAGRAM_MCP_ENV_VAR, "").strip().lower()
    if flag in _DISABLE_VALUES:
        return False
    # Never leak host ~/.local/share/ecosystem-registry.json into unrelated pytest runs.
    if os.environ.get("PYTEST_CURRENT_TEST") and not os.environ.get(REGISTRY_ENV_VAR, "").strip():
        return False
    return get_registry_path().is_file()


def build_pentagram_mcp_specs() -> dict[str, dict[str, Any]]:
    """Build ``MCPServerConfig``-compatible dicts for registry-declared MCP peers."""
    specs: dict[str, dict[str, Any]] = {}
    for server_name, service_key, token_key in _PENTAGRAM_MCP_PEERS:
        entry = get_service_entry(service_key)
        mcp_url = str(entry.get("mcp") or "").strip()
        if not mcp_url:
            continue

        headers: dict[str, str] = {"X-Pentagram-Client": "deepTutor"}
        token = get_pentagram_token(token_key)
        if token:
            headers["Authorization"] = f"Bearer {token}"

        specs[server_name] = {
            "type": "streamableHttp",
            "url": mcp_url,
            "headers": headers,
            "enabled": True,
            "allow_private_network": True,
            "catalog_entry": "pentagram",
        }
    return specs


def merge_pentagram_mcp_servers(config: Any, *, server_config_cls: Any) -> Any:
    """Merge Pentagram loopback MCP peers into a loaded ``MCPConfig`` without overriding user entries."""
    if not _should_inject_mcp():
        return config

    specs = build_pentagram_mcp_specs()
    if not specs:
        return config

    servers = dict(getattr(config, "servers", {}) or {})
    changed = False
    for name, raw_spec in specs.items():
        if name in servers:
            continue
        servers[name] = server_config_cls.model_validate(raw_spec)
        changed = True

    if changed:
        config.servers = servers
    return config
