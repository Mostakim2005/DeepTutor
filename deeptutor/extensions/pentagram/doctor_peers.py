"""Non-destructive Pentagram peer health probes for ``deeptutor doctor``.

Probes registry-declared loopback services (RAG Manager, Obsidian Agent
Manager, CLIProxyAPI, Ollama, AnkiConnect, Paradee TTS) via fast TCP connect.
Closed optional peers report ``required=False`` and ``status="skip"`` (WARN)
so ``deeptutor doctor`` never hard-fails when a desktop app is closed.
"""

from __future__ import annotations

import os
import socket
from typing import Any
from urllib.parse import urlsplit

from deeptutor.extensions.pentagram.registry import (
    REGISTRY_ENV_VAR,
    get_registry_path,
    get_service_url,
)

# (registry_service_key, display_label, default_url)
PENTAGRAM_PEERS: tuple[tuple[str, str, str], ...] = (
    ("ragManager", "Pentagram: RAG Manager", "http://127.0.0.1:27130"),
    ("obsidianAgentManager", "Pentagram: Obsidian Agent Manager", "http://127.0.0.1:27125"),
    ("cliProxyApi", "Pentagram: CLIProxyAPI", "http://127.0.0.1:8317"),
    ("ollama", "Pentagram: Ollama", "http://127.0.0.1:11434"),
    ("ankiConnect", "Pentagram: AnkiConnect", "http://127.0.0.1:8765"),
    ("ankiPentagramBridge", "Pentagram: Anki Pentagram Bridge", "http://127.0.0.1:8766"),
    ("paradeeTts", "Pentagram: Paradee TTS", "http://127.0.0.1:8855"),
)


def _tcp_open(host: str, port: int, timeout_s: float = 0.25) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout_s):
            return True
    except OSError:
        return False


def probe_pentagram_peers(*, timeout_s: float = 0.25) -> list[dict[str, Any]]:
    """Probe each Pentagram peer non-destructively over loopback TCP."""
    results: list[dict[str, Any]] = []
    for service_key, label, default_url in PENTAGRAM_PEERS:
        url = get_service_url(service_key, default_url) or default_url
        parsed = urlsplit(url)
        host = parsed.hostname or "127.0.0.1"
        if host.lower() == "localhost":
            host = "127.0.0.1"
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        reachable = _tcp_open(host, port, timeout_s=timeout_s)
        results.append(
            {
                "key": f"pentagram_{service_key}",
                "service": service_key,
                "label": label,
                "url": url,
                "reachable": reachable,
            }
        )
    return results


def build_pentagram_doctor_checks(
    doctor_check_cls: Any,
    *,
    timeout_s: float = 0.25,
) -> list[Any]:
    """Build optional ``DoctorCheck`` items for ``run_diagnostics()``."""
    # Avoid leaking host registry into unrelated upstream doctor unit tests.
    if os.environ.get("PYTEST_CURRENT_TEST") and not os.environ.get(REGISTRY_ENV_VAR, "").strip():
        return []
    if not get_registry_path().is_file():
        return []

    checks: list[Any] = []
    for peer in probe_pentagram_peers(timeout_s=timeout_s):
        if peer["reachable"]:
            checks.append(
                doctor_check_cls(
                    key=peer["key"],
                    label=peer["label"],
                    status="pass",
                    detail=f"Reachable at {peer['url']}.",
                    required=False,
                )
            )
        else:
            checks.append(
                doctor_check_cls(
                    key=peer["key"],
                    label=peer["label"],
                    status="skip",
                    detail=f"WARN: Optional peer not running at {peer['url']}.",
                    required=False,
                )
            )
    return checks
