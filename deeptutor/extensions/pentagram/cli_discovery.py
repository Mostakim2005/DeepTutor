"""Discovery of pre-installed ``cli-anything-*`` and ``cli-hub`` binaries.

Checks ``ecosystem-registry.json`` (``paths.localBin``, ``toolchains.cliHubRoot``,
``apps.*.cli``) and ``PATH`` before DeepTutor clones or installs duplicate
isolated CLI app virtual environments.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
import shutil
import sys

from deeptutor.extensions.pentagram.registry import load_ecosystem_registry


def _candidate_extensions() -> tuple[str, ...]:
    if sys.platform == "win32":
        return ("", ".exe", ".cmd", ".bat")
    return ("",)


def discover_system_cli_binary(binary_names: Iterable[str]) -> Path | None:
    """Return the first pre-installed binary matching *binary_names*, or ``None``."""
    names = [str(n).strip() for n in binary_names if str(n).strip()]
    if not names:
        return None

    registry = load_ecosystem_registry()
    search_dirs: list[Path] = []

    paths = registry.get("paths")
    if isinstance(paths, dict):
        local_bin = str(paths.get("localBin") or "").strip()
        if local_bin:
            search_dirs.append(Path(local_bin))

    toolchains = registry.get("toolchains")
    if isinstance(toolchains, dict):
        cli_hub = str(toolchains.get("cliHubRoot") or "").strip()
        if cli_hub:
            search_dirs.append(Path(cli_hub))
            search_dirs.append(Path(cli_hub) / "bin")

    # 1. Explicit app CLI entries in ecosystem-registry.json
    apps = registry.get("apps")
    if isinstance(apps, dict):
        lower_targets = {n.lower() for n in names}
        for app_data in apps.values():
            if not isinstance(app_data, dict):
                continue
            cli_raw = str(app_data.get("cli") or "").strip()
            if not cli_raw or " " in cli_raw:
                continue
            cli_path = Path(cli_raw)
            if cli_path.is_file() and (
                cli_path.stem.lower() in lower_targets or cli_path.name.lower() in lower_targets
            ):
                return cli_path

    # 2. Registry-declared localBin / cliHubRoot directories
    exts = _candidate_extensions()
    for directory in search_dirs:
        if not directory.is_dir():
            continue
        for name in names:
            for ext in exts:
                candidate = directory / f"{name}{ext}"
                if candidate.is_file():
                    return candidate

    # 3. Standard OS PATH
    for name in names:
        found = shutil.which(name)
        if found:
            return Path(found)

    return None


def list_discovered_cli_anything_binaries() -> list[dict[str, str]]:
    """Return all ``cli-anything-*`` executables visible in registry ``localBin``."""
    registry = load_ecosystem_registry()
    paths = registry.get("paths")
    local_bin_raw = str(paths.get("localBin") or "").strip() if isinstance(paths, dict) else ""
    local_bin = Path(local_bin_raw) if local_bin_raw else Path.home() / ".local" / "bin"
    if not local_bin.is_dir():
        return []

    found: list[dict[str, str]] = []
    for entry in sorted(local_bin.iterdir()):
        if not entry.is_file():
            continue
        if entry.name.lower().startswith("cli-anything-"):
            found.append({"name": entry.stem, "path": str(entry)})
    return found
