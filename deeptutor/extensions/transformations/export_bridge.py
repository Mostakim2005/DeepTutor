"""Export insight cards to Obsidian ``Zettelkasten`` (:27125 live-first + atomic disk fallback) and RAG Manager (:27130)."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import tempfile
from typing import Any
import urllib.error
import urllib.parse
import urllib.request
import warnings

from deeptutor.extensions.pentagram.obsidian_live import (
    DEFAULT_OBSIDIAN_LIVE_URL,
    is_live_obsidian_enabled,
    try_live_read,
)
from deeptutor.extensions.pentagram.rag_manager import DEFAULT_RAG_MANAGER_URL
from deeptutor.extensions.pentagram.registry import (
    get_app_entry,
    get_pentagram_token,
    get_service_entry,
    get_service_url,
    load_ecosystem_registry,
)

logger = logging.getLogger(__name__)

DEFAULT_OBSIDIAN_VAULT_NAME = "Zettelkasten"
DEFAULT_INSIGHTS_SUBDIR = "DeepTutor/Staging"
DEFAULT_STAGING_STATUS = "unverified-ai-intake"
DEFAULT_STAGING_GRAPH_TIER = "staging"
_VERIFIED_GRAPH_TIERS = frozenset({"verified", "personal_kg"})


def resolve_vault_name(vault_name: str | None = None) -> str:
    """Resolve the canonical Obsidian vault name from args or Pentagram registry."""
    if vault_name and vault_name.strip():
        return vault_name.strip()
    for entry in (
        get_app_entry("obsidian"),
        get_service_entry("obsidianAgentManager"),
    ):
        raw = entry.get("vaultName") or entry.get("vault_name")
        if isinstance(raw, str) and raw.strip():
            return raw.strip()
    return DEFAULT_OBSIDIAN_VAULT_NAME


def build_insight_xref_id(source_id: str, insight_id: str) -> str:
    clean_source = re.sub(r"[^A-Za-z0-9._:-]", "_", (source_id or "source").strip())
    clean_insight = re.sub(r"[^A-Za-z0-9._:-]", "_", (insight_id or "").strip())
    if not clean_insight:
        clean_insight = hashlib.sha256(clean_source.encode("utf-8")).hexdigest()[:12]
    return f"deeptutor:insight:{clean_source}:{clean_insight}"


def _slugify(value: str, fallback: str = "insight") -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", (value or "").strip()).strip("-.")
    return slug[:80] or fallback


def build_obsidian_uri(vault_name: str, rel_path: str) -> str:
    encoded_vault = urllib.parse.quote(vault_name, safe="")
    encoded_file = urllib.parse.quote(rel_path, safe="/")
    return f"obsidian://open?vault={encoded_vault}&file={encoded_file}"


def _extract_vault_entry_path(entry: Any) -> Path | None:
    if isinstance(entry, str) and entry.strip():
        return Path(entry.strip())
    if isinstance(entry, dict):
        for key in ("path", "dir", "root"):
            raw = entry.get(key)
            if isinstance(raw, str) and raw.strip():
                return Path(raw.strip())
    return None


def resolve_vault_dir(
    vault_dir: Path | str | None = None,
    *,
    vault_name: str | None = None,
) -> Path | None:
    """Locate the configured Obsidian vault directory (default ``Zettelkasten``)."""
    if vault_dir is not None:
        candidate = Path(vault_dir)
        return candidate if candidate.is_dir() else None

    candidates: list[Path] = []
    for env_key in ("OBS_VAULT_PATH", "DEEPTUTOR_OBSIDIAN_VAULT_DIR"):
        raw = os.environ.get(env_key, "").strip()
        if raw:
            candidates.append(Path(raw))

    resolved_name = resolve_vault_name(vault_name)
    registry = load_ecosystem_registry()
    vaults = registry.get("vaults")
    if isinstance(vaults, dict):
        lookup_keys = (
            resolved_name,
            resolved_name.lower(),
            DEFAULT_OBSIDIAN_VAULT_NAME,
            "zettelkasten",
        )
        for key in lookup_keys:
            path = _extract_vault_entry_path(vaults.get(key))
            if path is not None:
                candidates.append(path)
        for v_key, v_entry in vaults.items():
            if str(v_key).lower() == resolved_name.lower():
                path = _extract_vault_entry_path(v_entry)
                if path is not None:
                    candidates.append(path)

    for entry in (
        get_service_entry("obsidianAgentManager"),
        get_app_entry("obsidian"),
    ):
        for key in ("vaultPath", "vault_path", "vaultDir"):
            raw = entry.get(key)
            if isinstance(raw, str) and raw.strip():
                candidates.append(Path(raw.strip()))

    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return None


def resolve_nihon_vault_dir(vault_dir: Path | str | None = None) -> Path | None:
    """Deprecated alias for :func:`resolve_vault_dir` (defaults to ``Zettelkasten``)."""
    warnings.warn(
        "resolve_nihon_vault_dir is deprecated; use resolve_vault_dir instead.",
        DeprecationWarning,
        stacklevel=2,
    )
    return resolve_vault_dir(vault_dir)


def _atomic_write_text(target: Path, text: str) -> None:
    """Write UTF-8 text (without BOM) atomically via temp-file + fsync + replace."""
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{target.stem}.",
        suffix=".tmp",
        dir=str(target.parent),
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, target)
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _is_protected_human_note(frontmatter: dict[str, Any]) -> bool:
    """Return True when an existing note has been promoted out of AI staging."""
    graph_tier = str(frontmatter.get("graph_tier") or "").strip().lower()
    if graph_tier in _VERIFIED_GRAPH_TIERS:
        return True
    status = str(frontmatter.get("status") or "").strip().lower()
    if status and status != DEFAULT_STAGING_STATUS:
        return True
    return False


def _owned_metadata_patch(frontmatter: dict[str, Any]) -> dict[str, Any]:
    """Extract only DeepTutor-owned metadata keys safe to patch onto a promoted note."""
    patch: dict[str, Any] = {}
    for key in ("xref_id", "source_app", "source_uri", "updated_at"):
        if key in frontmatter and frontmatter[key] not in (None, ""):
            patch[key] = frontmatter[key]
    if frontmatter.get("cluster_slug"):
        patch["cluster_slug"] = frontmatter["cluster_slug"]
    return patch


def _render_insight_markdown(
    insight: dict[str, Any],
    xref_id: str,
    *,
    status: str = DEFAULT_STAGING_STATUS,
    graph_tier: str = DEFAULT_STAGING_GRAPH_TIER,
) -> tuple[dict[str, Any], str, str]:
    title = str(insight.get("title") or insight.get("source_id") or "Insight").strip()
    source_id = str(insight.get("source_id") or "").strip()
    insight_id = str(insight.get("id") or "").strip()
    url = str(insight.get("url") or "").strip()
    now_iso = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    created_at = str(insight.get("created_at") or now_iso)
    updated_at = str(insight.get("updated_at") or created_at)
    date_str = created_at[:10] if re.match(r"^\d{4}-\d{2}-\d{2}", created_at) else now_iso[:10]
    source_uri = (
        str(insight.get("source_uri") or "").strip()
        or url
        or f"deeptutor://note/{insight_id or source_id or 'insight'}"
    )

    raw_aliases = insight.get("aliases")
    aliases: list[str] = []
    if isinstance(raw_aliases, list):
        for item in raw_aliases:
            val = str(item).strip()
            if val and val.lower() != title.lower() and val not in aliases:
                aliases.append(val)

    raw_tags = insight.get("tags")
    tags = ["deeptutor", "insight", "staging"]
    if isinstance(raw_tags, list):
        for tag in raw_tags:
            clean = str(tag).strip().lstrip("#")
            if clean and clean not in tags:
                tags.append(clean)

    frontmatter: dict[str, Any] = {
        "title": title,
        "date": date_str,
        "updated_at": updated_at,
        "xref_id": xref_id,
        "source_app": "deeptutor",
        "source_uri": source_uri,
        "aliases": aliases,
        "tags": tags,
        "status": status,
        "graph_tier": graph_tier,
        "source_id": source_id,
        "insight_id": insight_id,
        "transformation_id": str(insight.get("transformation_id") or ""),
        "created_at": created_at,
    }
    if url:
        frontmatter["url"] = url
    cluster_slug = str(insight.get("cluster_slug") or "").strip()
    if cluster_slug:
        frontmatter["cluster_slug"] = cluster_slug

    body_lines = [f"# {title}", ""]
    if url:
        body_lines.append(f"- **Source URL:** {url}")
    body_lines.append(f"- **xref_id:** `{xref_id}`")
    body_lines.append(f"- **Graph Tier:** `{graph_tier}` (`{status}`)")
    body_lines.append("")
    body_lines.append(str(insight.get("content") or "").strip())
    body_lines.append("")
    body = "\n".join(body_lines)
    from deeptutor.capabilities.obsidian import vault as vault_ops

    full_markdown = vault_ops._compose_note(frontmatter, body)
    return frontmatter, body, full_markdown


def _obsidian_headers(content_type: str) -> dict[str, str]:
    headers = {
        "Content-Type": content_type,
        "X-Pentagram-Client": "deepTutor",
    }
    token = get_pentagram_token("obsidianAgentManager")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _try_live_obsidian_patch_frontmatter(
    rel_path: str,
    frontmatter_patch: dict[str, Any],
    timeout_s: float = 2.0,
) -> bool:
    """Safely patch only owned frontmatter keys via Obsidian Agent Manager ``POST /edit``."""
    if not is_live_obsidian_enabled() or not frontmatter_patch:
        return False
    base_url = (
        get_service_url("obsidianAgentManager", DEFAULT_OBSIDIAN_LIVE_URL)
        or DEFAULT_OBSIDIAN_LIVE_URL
    ).rstrip("/")
    payload = {
        "path": rel_path.replace("\\", "/").lstrip("/"),
        "mode": "patch_frontmatter",
        "frontmatterPatch": frontmatter_patch,
    }
    req = urllib.request.Request(
        f"{base_url}/edit",
        data=json.dumps(payload).encode("utf-8"),
        headers=_obsidian_headers("application/json; charset=utf-8"),
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            return 200 <= getattr(resp, "status", 200) < 300
    except (urllib.error.URLError, urllib.error.HTTPError, OSError) as exc:
        logger.debug("Obsidian live /edit patch unavailable (%s).", exc)
        return False


def _try_live_obsidian_put(
    rel_path: str,
    markdown_text: str,
    timeout_s: float = 2.0,
    *,
    frontmatter: dict[str, Any] | None = None,
    allow_overwrite: bool = False,
) -> str | bool:
    """Upsert a note via Obsidian Agent Manager (:27125) without blindly overwriting human notes."""
    if not is_live_obsidian_enabled():
        return False

    existing = try_live_read(rel_path, timeout_s=min(timeout_s, 1.5))
    if existing is not None and not allow_overwrite:
        existing_fm = (
            existing.get("frontmatter") if isinstance(existing.get("frontmatter"), dict) else {}
        )
        if not existing_fm and isinstance(existing.get("body"), str):
            from deeptutor.capabilities.obsidian import vault as vault_ops

            existing_fm, _ = vault_ops.split_frontmatter(existing["body"])
        if _is_protected_human_note(existing_fm):
            patch = _owned_metadata_patch(frontmatter or {})
            if _try_live_obsidian_patch_frontmatter(rel_path, patch, timeout_s=timeout_s):
                return "live_patched"
            return False

    base_url = (
        get_service_url("obsidianAgentManager", DEFAULT_OBSIDIAN_LIVE_URL)
        or DEFAULT_OBSIDIAN_LIVE_URL
    ).rstrip("/")
    encoded = urllib.parse.quote(rel_path.replace("\\", "/").lstrip("/"), safe="/")
    req = urllib.request.Request(
        f"{base_url}/vault/{encoded}",
        data=markdown_text.encode("utf-8"),
        headers=_obsidian_headers("text/markdown; charset=utf-8"),
        method="PUT",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            return "live" if 200 <= getattr(resp, "status", 200) < 300 else False
    except (urllib.error.URLError, urllib.error.HTTPError, OSError) as exc:
        logger.debug("Obsidian live PUT unavailable (%s); falling back to disk.", exc)
        return False


def _post_rag_ingest_event(
    *,
    xref_id: str,
    note_path: str,
    title: str,
    content: str,
    url: str = "",
    status: str = DEFAULT_STAGING_STATUS,
    graph_tier: str = DEFAULT_STAGING_GRAPH_TIER,
    rag_url: str | None = None,
    rag_token: str | None = None,
    timeout_s: float = 3.0,
) -> tuple[bool, int | None, str | None]:
    endpoint = (
        rag_url or get_service_url("ragManager", DEFAULT_RAG_MANAGER_URL) or DEFAULT_RAG_MANAGER_URL
    ).rstrip("/") + "/v1/ingest/event"
    token = rag_token if rag_token is not None else get_pentagram_token("ragManager")
    payload = {
        "event": "note_upserted",
        "source": "deepTutor",
        "xref_id": xref_id,
        "path": note_path,
        "title": title,
        "url": url,
        "content": content,
        "status": status,
        "graph_tier": graph_tier,
    }
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "X-Pentagram-Client": "deepTutor",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            return True, getattr(resp, "status", 200), None
    except urllib.error.HTTPError as exc:
        return False, exc.code, str(exc)
    except (urllib.error.URLError, OSError) as exc:
        return False, None, str(exc)


def export_insight_to_obsidian_and_rag_sync(
    insight: dict[str, Any],
    *,
    vault_dir: Path | str | None = None,
    vault_name: str | None = None,
    subdir: str = DEFAULT_INSIGHTS_SUBDIR,
    allow_overwrite: bool = False,
    rag_url: str | None = None,
    rag_token: str | None = None,
) -> dict[str, Any]:
    """Write a staging ``xref_id`` note to Obsidian ``Zettelkasten`` and notify RAG Manager."""
    resolved_vault_name = resolve_vault_name(vault_name)
    xref_id = build_insight_xref_id(
        str(insight.get("source_id") or ""),
        str(insight.get("id") or ""),
    )
    slug = _slugify(f"{insight.get('source_id', '')}-{insight.get('id', '')}")
    clean_subdir = subdir.replace("\\", "/").strip("/") or DEFAULT_INSIGHTS_SUBDIR
    rel_path = f"{clean_subdir}/{slug}.md"
    frontmatter, _body, full_markdown = _render_insight_markdown(insight, xref_id)

    transport = "none"
    written_path: str | None = None
    live_result = _try_live_obsidian_put(
        rel_path,
        full_markdown,
        frontmatter=frontmatter,
        allow_overwrite=allow_overwrite,
    )
    if live_result:
        transport = live_result if isinstance(live_result, str) else "live"
        written_path = rel_path
    else:
        resolved_vault = resolve_vault_dir(vault_dir, vault_name=resolved_vault_name)
        if resolved_vault is not None:
            from deeptutor.capabilities.obsidian import vault as vault_ops

            target = vault_ops._safe_join(resolved_vault, rel_path)
            if target.exists() and not allow_overwrite:
                existing_fm, existing_body = vault_ops.split_frontmatter(
                    vault_ops._read_text_exact(target)
                )
                if _is_protected_human_note(existing_fm):
                    merged_fm = {**existing_fm, **_owned_metadata_patch(frontmatter)}
                    _atomic_write_text(target, vault_ops._compose_note(merged_fm, existing_body))
                    transport = "disk_patched"
                    written_path = str(target)
                else:
                    _atomic_write_text(target, full_markdown)
                    transport = "disk"
                    written_path = str(target)
            else:
                _atomic_write_text(target, full_markdown)
                transport = "disk"
                written_path = str(target)

    rag_ok, rag_status, rag_error = _post_rag_ingest_event(
        xref_id=xref_id,
        note_path=written_path or rel_path,
        title=str(insight.get("title") or slug),
        content=full_markdown,
        url=str(insight.get("url") or ""),
        status=str(frontmatter["status"]),
        graph_tier=str(frontmatter["graph_tier"]),
        rag_url=rag_url,
        rag_token=rag_token,
    )

    return {
        "xref_id": xref_id,
        "vault_name": resolved_vault_name,
        "rel_path": rel_path,
        "note_path": written_path,
        "status": frontmatter["status"],
        "graph_tier": frontmatter["graph_tier"],
        "obsidian_transport": transport,
        "obsidian_uri": build_obsidian_uri(resolved_vault_name, rel_path),
        "rag_ingested": rag_ok,
        "rag_status": rag_status,
        "rag_error": rag_error,
    }


async def export_insight_to_obsidian_and_rag(
    insight: dict[str, Any],
    *,
    vault_dir: Path | str | None = None,
    vault_name: str | None = None,
    subdir: str = DEFAULT_INSIGHTS_SUBDIR,
    allow_overwrite: bool = False,
    rag_url: str | None = None,
    rag_token: str | None = None,
) -> dict[str, Any]:
    """Async wrapper for :func:`export_insight_to_obsidian_and_rag_sync`."""
    return await asyncio.to_thread(
        export_insight_to_obsidian_and_rag_sync,
        insight,
        vault_dir=vault_dir,
        vault_name=vault_name,
        subdir=subdir,
        allow_overwrite=allow_overwrite,
        rag_url=rag_url,
        rag_token=rag_token,
    )
