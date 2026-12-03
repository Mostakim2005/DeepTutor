"""Export insight cards to Obsidian ``Nihon`` (:27125 live-first + disk fallback) and RAG Manager (:27130)."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import hashlib
import json
import logging
import os
from pathlib import Path
import re
from typing import Any
import urllib.error
import urllib.parse
import urllib.request

from deeptutor.capabilities.obsidian import vault as vault_ops
from deeptutor.extensions.pentagram.obsidian_live import (
    DEFAULT_OBSIDIAN_LIVE_URL,
    is_live_obsidian_enabled,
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

DEFAULT_OBSIDIAN_VAULT_NAME = "Nihon"
DEFAULT_INSIGHTS_SUBDIR = "DeepTutor/Insights"


def build_insight_xref_id(source_id: str, insight_id: str) -> str:
    clean_source = re.sub(r"[^A-Za-z0-9._:-]", "_", (source_id or "source").strip())
    clean_insight = re.sub(r"[^A-Za-z0-9._:-]", "_", (insight_id or "").strip())
    if not clean_insight:
        clean_insight = hashlib.sha256(clean_source.encode("utf-8")).hexdigest()[:12]
    return f"deeptutor:insight:{clean_source}:{clean_insight}"


def _slugify(value: str, fallback: str = "insight") -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", (value or "").strip()).strip("-.")
    return (slug[:80] or fallback)


def build_obsidian_uri(vault_name: str, rel_path: str) -> str:
    encoded_vault = urllib.parse.quote(vault_name, safe="")
    encoded_file = urllib.parse.quote(rel_path, safe="/")
    return f"obsidian://open?vault={encoded_vault}&file={encoded_file}"


def resolve_nihon_vault_dir(vault_dir: Path | str | None = None) -> Path | None:
    """Locate the Obsidian ``Nihon`` vault directory from args, env, or Pentagram registry."""
    if vault_dir is not None:
        candidate = Path(vault_dir)
        return candidate if candidate.is_dir() else None

    candidates: list[Path] = []
    for env_key in ("OBS_VAULT_PATH", "DEEPTUTOR_OBSIDIAN_VAULT_DIR"):
        raw = os.environ.get(env_key, "").strip()
        if raw:
            candidates.append(Path(raw))

    registry = load_ecosystem_registry()
    vaults = registry.get("vaults")
    if isinstance(vaults, dict):
        nihon = vaults.get(DEFAULT_OBSIDIAN_VAULT_NAME) or vaults.get("nihon")
        if isinstance(nihon, str) and nihon.strip():
            candidates.append(Path(nihon.strip()))
        elif isinstance(nihon, dict):
            for key in ("path", "dir", "root"):
                raw = nihon.get(key)
                if isinstance(raw, str) and raw.strip():
                    candidates.append(Path(raw.strip()))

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


def _render_insight_markdown(insight: dict[str, Any], xref_id: str) -> tuple[dict[str, Any], str, str]:
    title = str(insight.get("title") or insight.get("source_id") or "Insight").strip()
    source_id = str(insight.get("source_id") or "").strip()
    url = str(insight.get("url") or "").strip()
    created_at = str(insight.get("created_at") or datetime.now(timezone.utc).isoformat())
    frontmatter: dict[str, Any] = {
        "xref_id": xref_id,
        "source_id": source_id,
        "insight_id": str(insight.get("id") or ""),
        "transformation_id": str(insight.get("transformation_id") or ""),
        "title": title,
        "created_at": created_at,
        "tags": ["deeptutor", "insight"],
    }
    if url:
        frontmatter["url"] = url

    body_lines = [f"# {title}", ""]
    if url:
        body_lines.append(f"- **Source URL:** {url}")
    body_lines.append(f"- **xref_id:** `{xref_id}`")
    body_lines.append("")
    body_lines.append(str(insight.get("content") or "").strip())
    body_lines.append("")
    body = "\n".join(body_lines)
    full_markdown = vault_ops._compose_note(frontmatter, body)
    return frontmatter, body, full_markdown


def _try_live_obsidian_put(rel_path: str, markdown_text: str, timeout_s: float = 2.0) -> bool:
    """Write a note via Obsidian Agent Manager (:27125) ``PUT /vault/<rel_path>``."""
    if not is_live_obsidian_enabled():
        return False
    base_url = (
        get_service_url("obsidianAgentManager", DEFAULT_OBSIDIAN_LIVE_URL)
        or DEFAULT_OBSIDIAN_LIVE_URL
    ).rstrip("/")
    encoded = urllib.parse.quote(rel_path.replace("\\", "/").lstrip("/"), safe="/")
    headers = {
        "Content-Type": "text/markdown; charset=utf-8",
        "X-Pentagram-Client": "deepTutor",
    }
    token = get_pentagram_token("obsidianAgentManager")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = urllib.request.Request(
        f"{base_url}/vault/{encoded}",
        data=markdown_text.encode("utf-8"),
        headers=headers,
        method="PUT",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            return 200 <= getattr(resp, "status", 200) < 300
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
    rag_url: str | None = None,
    rag_token: str | None = None,
    timeout_s: float = 3.0,
) -> tuple[bool, int | None, str | None]:
    endpoint = (
        rag_url
        or get_service_url("ragManager", DEFAULT_RAG_MANAGER_URL)
        or DEFAULT_RAG_MANAGER_URL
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
    vault_name: str = DEFAULT_OBSIDIAN_VAULT_NAME,
    rag_url: str | None = None,
    rag_token: str | None = None,
) -> dict[str, Any]:
    """Write a canonical ``xref_id`` note to Obsidian ``Nihon`` and trigger RAG Manager ingest."""
    xref_id = build_insight_xref_id(
        str(insight.get("source_id") or ""),
        str(insight.get("id") or ""),
    )
    slug = _slugify(f"{insight.get('source_id', '')}-{insight.get('id', '')}")
    rel_path = f"{DEFAULT_INSIGHTS_SUBDIR}/{slug}.md"
    frontmatter, body, full_markdown = _render_insight_markdown(insight, xref_id)

    transport = "none"
    written_path: str | None = None
    if _try_live_obsidian_put(rel_path, full_markdown):
        transport = "live"
        written_path = rel_path
    else:
        resolved_vault = resolve_nihon_vault_dir(vault_dir)
        if resolved_vault is not None:
            target = vault_ops._safe_join(resolved_vault, rel_path)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(vault_ops._compose_note(frontmatter, body), encoding="utf-8")
            transport = "disk"
            written_path = str(target)

    rag_ok, rag_status, rag_error = _post_rag_ingest_event(
        xref_id=xref_id,
        note_path=written_path or rel_path,
        title=str(insight.get("title") or slug),
        content=full_markdown,
        url=str(insight.get("url") or ""),
        rag_url=rag_url,
        rag_token=rag_token,
    )

    return {
        "xref_id": xref_id,
        "rel_path": rel_path,
        "note_path": written_path,
        "obsidian_transport": transport,
        "obsidian_uri": build_obsidian_uri(vault_name, rel_path),
        "rag_ingested": rag_ok,
        "rag_status": rag_status,
        "rag_error": rag_error,
    }


async def export_insight_to_obsidian_and_rag(
    insight: dict[str, Any],
    *,
    vault_dir: Path | str | None = None,
    vault_name: str = DEFAULT_OBSIDIAN_VAULT_NAME,
    rag_url: str | None = None,
    rag_token: str | None = None,
) -> dict[str, Any]:
    """Async wrapper for :func:`export_insight_to_obsidian_and_rag_sync`."""
    return await asyncio.to_thread(
        export_insight_to_obsidian_and_rag_sync,
        insight,
        vault_dir=vault_dir,
        vault_name=vault_name,
        rag_url=rag_url,
        rag_token=rag_token,
    )
