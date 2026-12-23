"""Live-first Obsidian Agent Manager (:27125) transport with disk fallback.

Tries the local Obsidian Agent Manager / Local REST API endpoint when Obsidian
is open (allowing access to live/unsaved buffer state and fast index search).
Whenever the peer is closed or returns an error, every helper returns ``None``
so callers fall back cleanly to local Markdown reads in ``vault.py``.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any
import urllib.error
import urllib.parse
import urllib.request

from deeptutor.extensions.pentagram.registry import get_pentagram_token, get_service_url

logger = logging.getLogger(__name__)

DEFAULT_OBSIDIAN_LIVE_URL = "http://127.0.0.1:27125"
_DISABLE_VALUES = frozenset({"0", "false", "no", "off", "disabled"})


def is_live_obsidian_enabled() -> bool:
    raw = os.environ.get("DEEPTUTOR_OBSIDIAN_LIVE", "").strip().lower()
    return raw not in _DISABLE_VALUES


def _build_headers(*, accept: str = "application/json") -> dict[str, str]:
    headers = {
        "Accept": accept,
        "X-Pentagram-Client": "deepTutor",
    }
    token = get_pentagram_token("obsidianAgentManager")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _obsidian_base_url() -> str:
    return (
        get_service_url("obsidianAgentManager", DEFAULT_OBSIDIAN_LIVE_URL)
        or DEFAULT_OBSIDIAN_LIVE_URL
    ).rstrip("/")


def try_live_search(
    query: str,
    *,
    limit: int = 20,
    timeout_s: float = 1.5,
) -> list[dict[str, Any]] | None:
    """Query Obsidian Agent Manager ``POST /search/simple/``; return ``None`` on fallback."""
    if not is_live_obsidian_enabled() or not query.strip():
        return None

    base_url = _obsidian_base_url()
    qs = urllib.parse.urlencode({"query": query.strip(), "contextLength": 160})
    req = urllib.request.Request(
        f"{base_url}/search/simple/?{qs}",
        data=b"",
        headers=_build_headers(accept="application/json"),
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
        parsed = json.loads(raw) if raw.strip() else []
    except (urllib.error.URLError, urllib.error.HTTPError, OSError, ValueError) as exc:
        logger.debug("Obsidian live search unavailable (%s); falling back to disk.", exc)
        return None

    if not isinstance(parsed, list):
        return None

    results: list[dict[str, Any]] = []
    for item in parsed[:limit]:
        if not isinstance(item, dict):
            continue
        filename = str(item.get("filename") or item.get("path") or "").strip()
        if not filename:
            continue
        matches = item.get("matches")
        snippet = ""
        if isinstance(matches, list) and matches:
            first = matches[0]
            if isinstance(first, dict):
                snippet = str(first.get("context") or "").strip()
        results.append(
            {
                "path": filename,
                "score": item.get("score"),
                "snippet": snippet,
                "transport": "live",
            }
        )
    return results


def try_live_read(
    note_ref: str,
    *,
    timeout_s: float = 1.5,
) -> dict[str, Any] | None:
    """Read an active or vault-relative note from Obsidian (:27125); return ``None`` on fallback."""
    if not is_live_obsidian_enabled():
        return None

    ref = note_ref.strip()
    if not ref:
        return None

    base_url = _obsidian_base_url()
    if ref.lower() in {"active", "@active"}:
        url = f"{base_url}/active/"
        resolved_path = "active"
    else:
        normalized = ref.replace("\\", "/").lstrip("/")
        if not normalized.lower().endswith(".md"):
            normalized = f"{normalized}.md"
        encoded = urllib.parse.quote(normalized, safe="/")
        url = f"{base_url}/vault/{encoded}"
        resolved_path = normalized

    req = urllib.request.Request(
        url,
        headers=_build_headers(accept="text/markdown, application/json"),
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            content_type = resp.headers.get("Content-Type", "")
            raw = resp.read().decode("utf-8", errors="replace")
    except (urllib.error.URLError, urllib.error.HTTPError, OSError) as exc:
        logger.debug(
            "Obsidian live read unavailable for '%s' (%s); falling back to disk.", ref, exc
        )
        return None

    if "application/json" in content_type.lower():
        try:
            data = json.loads(raw)
            if isinstance(data, dict):
                body = str(data.get("content") or data.get("body") or "")
                return {
                    "path": str(data.get("path") or resolved_path),
                    "frontmatter": data.get("frontmatter") or {},
                    "body": body,
                    "transport": "live",
                }
        except ValueError:
            return None

    return {
        "path": resolved_path,
        "frontmatter": {},
        "body": raw,
        "transport": "live",
    }
