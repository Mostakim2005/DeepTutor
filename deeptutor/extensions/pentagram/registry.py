"""Read-only loader for ``ecosystem-registry.json`` and ``ecosystem-secrets.json``.

Both files live outside the repository (defaulting to
``~/.local/share/ecosystem-registry.json`` and
``~/.local/share/ecosystem-secrets.json``) and are optional: when absent or
unreadable, every helper degrades cleanly so standalone DeepTutor installs keep
working without any Pentagram setup.
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

REGISTRY_ENV_VAR = "LOCAL_ECOSYSTEM_REGISTRY"
SECRETS_ENV_VAR = "PENTAGRAM_SECRETS_FILE"


def get_registry_path() -> Path:
    """Return the path to ``ecosystem-registry.json``."""
    override = os.environ.get(REGISTRY_ENV_VAR, "").strip()
    if override:
        return Path(override)
    return Path.home() / ".local" / "share" / "ecosystem-registry.json"


def _read_json_file(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        # utf-8-sig handles UTF-8 with or without BOM defensively while reads stay safe.
        raw = path.read_text(encoding="utf-8-sig")
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError) as exc:
        logger.debug("Ignoring unreadable Pentagram JSON at %s: %s", path, exc)
        return {}


def load_ecosystem_registry() -> dict[str, Any]:
    """Load the ecosystem registry dict, or return ``{}`` when unavailable."""
    return _read_json_file(get_registry_path())


def get_service_entry(service_name: str) -> dict[str, Any]:
    """Return a ``services.<service_name>`` entry from the registry."""
    services = load_ecosystem_registry().get("services")
    if isinstance(services, dict):
        entry = services.get(service_name)
        if isinstance(entry, dict):
            return dict(entry)
    return {}


def get_service_url(service_name: str, default: str | None = None) -> str | None:
    """Return ``services.<service_name>.url`` (or *default* when absent)."""
    entry = get_service_entry(service_name)
    url = entry.get("url")
    if isinstance(url, str) and url.strip():
        return url.strip().rstrip("/")
    return default


def get_app_entry(app_name: str) -> dict[str, Any]:
    """Return an ``apps.<app_name>`` entry from the registry."""
    apps = load_ecosystem_registry().get("apps")
    if isinstance(apps, dict):
        entry = apps.get(app_name)
        if isinstance(entry, dict):
            return dict(entry)
    return {}


def get_secrets_path() -> Path:
    """Resolve the path to ``ecosystem-secrets.json``."""
    override = os.environ.get(SECRETS_ENV_VAR, "").strip()
    if override:
        return Path(override)

    paths = load_ecosystem_registry().get("paths")
    if isinstance(paths, dict):
        configured = paths.get("secretsFile")
        if isinstance(configured, str) and configured.strip():
            return Path(configured.strip())

    return Path.home() / ".local" / "share" / "ecosystem-secrets.json"


def get_pentagram_token(token_key: str = "deepTutor") -> str | None:
    """Read ``tokens.<token_key>`` from ``ecosystem-secrets.json`` without logging it."""
    data = _read_json_file(get_secrets_path())
    tokens = data.get("tokens")
    if isinstance(tokens, dict):
        value = tokens.get(token_key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def resolve_paradee_dir() -> Path | None:
    """Locate the local Paradee TTS directory via env, registry, or ``~/Services``.

    Replaces hardcoded personal user paths with portable discovery.
    """
    candidates: list[Path] = []

    env_dir = os.environ.get("PARADEE_TTS_DIR", "").strip()
    if env_dir:
        candidates.append(Path(env_dir))

    service_entry = get_service_entry("paradeeTts")
    for key in ("dir", "path", "repo", "installDir"):
        raw = service_entry.get(key)
        if isinstance(raw, str) and raw.strip():
            candidates.append(Path(raw.strip()))

    app_entry = get_app_entry("paradeeTts")
    for key in ("dir", "path", "repo", "installDir"):
        raw = app_entry.get(key)
        if isinstance(raw, str) and raw.strip():
            candidates.append(Path(raw.strip()))

    candidates.append(Path.home() / "Services" / "paradee-tts")

    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return None
