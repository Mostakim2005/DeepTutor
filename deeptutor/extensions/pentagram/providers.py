"""Pentagram LLM/embedding provider presets and loopback URL normalization.

Provides:
  * ``CLIProxyAPI`` (:8317) local gateway ``ProviderSpec`` factory.
  * Loopback normalization for Ollama URLs (``localhost`` -> ``127.0.0.1``)
    backed by ``ecosystem-registry.json``.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit, urlunsplit

from deeptutor.extensions.pentagram.registry import get_service_entry, get_service_url

DEFAULT_CLIPROXYAPI_BASE = "http://127.0.0.1:8317/v1"
DEFAULT_OLLAMA_BASE = "http://127.0.0.1:11434"
DEFAULT_OLLAMA_EMBED_URL = "http://127.0.0.1:11434/api/embed"


def get_cliproxyapi_base_url() -> str:
    """Resolve the CLIProxyAPI OpenAI-compatible base URL from the registry."""
    entry = get_service_entry("cliProxyApi")
    openai_base = str(entry.get("openaiBase") or "").strip()
    if openai_base:
        return openai_base.rstrip("/")
    base = get_service_url("cliProxyApi")
    if base:
        return f"{base.rstrip('/')}/v1"
    return DEFAULT_CLIPROXYAPI_BASE


def normalize_ollama_url(raw_url: str | None = None, *, default_path: str = "") -> str:
    """Normalize an Ollama URL to IPv4 loopback ``127.0.0.1`` (avoiding IPv6/localhost stalls)."""
    candidate = (raw_url or "").strip()
    if not candidate:
        base = get_service_url("ollama", DEFAULT_OLLAMA_BASE) or DEFAULT_OLLAMA_BASE
        candidate = f"{base.rstrip('/')}{default_path}"

    parsed = urlsplit(candidate)
    if parsed.hostname and parsed.hostname.lower() == "localhost":
        port = f":{parsed.port}" if parsed.port is not None else ""
        netloc = f"127.0.0.1{port}"
        return urlunsplit((parsed.scheme, netloc, parsed.path, parsed.query, parsed.fragment))
    return candidate


def build_cliproxyapi_provider_spec(provider_spec_cls: Any) -> Any:
    """Construct a ``ProviderSpec`` for the local CLIProxyAPI (:8317) gateway."""
    return provider_spec_cls(
        name="cliproxyapi",
        keywords=("cliproxyapi", "cliproxy", "cli-proxy-api", "cli-proxy"),
        env_key="CLIPROXYAPI_API_KEY",
        display_name="CLIProxyAPI (Local Gateway)",
        is_gateway=True,
        is_local=True,
        detect_by_base_keyword="8317",
        default_api_base=get_cliproxyapi_base_url(),
    )
