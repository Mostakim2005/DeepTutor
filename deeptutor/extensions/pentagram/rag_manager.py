"""Retrieval-only RAG pipeline backed by the local Pentagram RAG Manager (:27130).

Modeled after ``LightRagServerPipeline``: DeepTutor stores only a connection
pointer (``type: "rag_manager"``, ``rag_provider: "rag-manager"``) and never
duplicates files or embeddings. Retrieval forwards ``POST /retrieve`` to the
local RAG Manager with ``Authorization: Bearer <tokens.ragManager>`` and
preserves ``xref_id`` / deep-link provenance for cross-app grounding.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
import json
import logging
from typing import Any, Callable
import urllib.error
import urllib.request

from deeptutor.extensions.pentagram.registry import get_pentagram_token, get_service_url

logger = logging.getLogger(__name__)

RAG_MANAGER_KB_TYPE = "rag_manager"
RAG_MANAGER_PROVIDER = "rag-manager"
DEFAULT_RAG_MANAGER_URL = "http://127.0.0.1:27130"
SUPPORTED_MODES: tuple[str, ...] = (
    "hybrid",
    "graph",
    "associative",
    "summary",
    "semantic",
    "keyword",
)
DEFAULT_MODE = "hybrid"


class RagManagerNotConfiguredError(RuntimeError):
    """Raised when a rag_manager KB entry has no usable server URL."""


@dataclass(frozen=True)
class RagManagerConfig:
    server_url: str
    token: str | None = None
    collection: str | None = None
    cluster: str | None = None
    domain: str | None = None
    timeout_s: float = 15.0
    rerank: bool | None = None


def config_from_entry(entry: dict[str, Any] | None) -> RagManagerConfig:
    """Build a :class:`RagManagerConfig` from a KB entry + Pentagram registry."""
    data = entry if isinstance(entry, dict) else {}
    raw_url = str(data.get("server_url") or "").strip()
    if not raw_url:
        raw_url = get_service_url("ragManager", DEFAULT_RAG_MANAGER_URL) or DEFAULT_RAG_MANAGER_URL
    server_url = raw_url.rstrip("/")
    if not server_url:
        raise RagManagerNotConfiguredError("RAG Manager server_url is not configured.")

    token = str(data.get("api_key") or "").strip() or get_pentagram_token("ragManager")
    collection = str(data.get("collection") or data.get("workspace") or "").strip() or None
    cluster = str(data.get("cluster") or "").strip() or None
    domain = str(data.get("domain") or "").strip() or None
    timeout_raw = data.get("timeout_s")
    try:
        timeout_s = max(1.0, float(timeout_raw)) if timeout_raw is not None else 15.0
    except (TypeError, ValueError):
        timeout_s = 15.0
    rerank_raw = data.get("rerank")
    rerank = bool(rerank_raw) if isinstance(rerank_raw, bool) else None
    return RagManagerConfig(
        server_url=server_url,
        token=token,
        collection=collection,
        cluster=cluster,
        domain=domain,
        timeout_s=timeout_s,
        rerank=rerank,
    )


def _format_hit_content(hits: list[dict[str, Any]]) -> tuple[str, list[dict[str, Any]]]:
    """Normalize RAG Manager hits into DeepTutor ``content`` and ``sources``."""
    blocks: list[str] = []
    sources: list[dict[str, Any]] = []
    for idx, hit in enumerate(hits, start=1):
        if not isinstance(hit, dict):
            continue
        text = str(hit.get("text") or hit.get("content") or hit.get("snippet") or "").strip()
        xref_id = str(hit.get("xref_id") or hit.get("id") or "").strip()
        source_path = str(
            hit.get("source") or hit.get("path") or hit.get("title") or xref_id or f"result-{idx}"
        ).strip()
        uri = str(hit.get("uri") or hit.get("deep_link") or "").strip()
        collection = str(hit.get("collection") or "").strip()
        cluster = str(hit.get("cluster") or "").strip()
        domain = str(hit.get("domain") or "").strip()
        score = hit.get("score")

        header_parts = [f"[{idx}] {source_path}"]
        if xref_id:
            header_parts.append(f"(xref_id: {xref_id})")
        if uri:
            header_parts.append(f"<{uri}>")
        if text:
            blocks.append(f"{' '.join(header_parts)}\n{text}")

        source_entry: dict[str, Any] = {
            "source": source_path,
            "xref_id": xref_id,
            "uri": uri,
            "collection": collection,
            "provider": RAG_MANAGER_PROVIDER,
        }
        if cluster:
            source_entry["cluster"] = cluster
        if domain:
            source_entry["domain"] = domain
        if score is not None:
            source_entry["score"] = score
        if text:
            source_entry["snippet"] = text[:320]
        sources.append(source_entry)

    return "\n\n".join(blocks), sources


class RagManagerClient:
    """Thin stdlib HTTP client for ``POST /retrieve`` on RAG Manager."""

    def __init__(self, config: RagManagerConfig) -> None:
        self.config = config

    def _post_retrieve_sync(
        self,
        query: str,
        *,
        mode: str = DEFAULT_MODE,
        top_k: int = 8,
        cluster: str | None = None,
        domain: str | None = None,
    ) -> dict[str, Any]:
        endpoint = f"{self.config.server_url}/retrieve"
        payload: dict[str, Any] = {
            "query": query,
            "top_k": top_k,
            "mode": mode,
        }
        if self.config.collection:
            payload["collection"] = self.config.collection
        resolved_cluster = str(
            cluster if cluster is not None else (self.config.cluster or "")
        ).strip()
        resolved_domain = str(domain if domain is not None else (self.config.domain or "")).strip()
        if resolved_cluster:
            payload["cluster"] = resolved_cluster
        if resolved_domain:
            payload["domain"] = resolved_domain
        if self.config.rerank is not None:
            payload["rerank"] = self.config.rerank

        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-Pentagram-Client": "deepTutor",
        }
        if self.config.token:
            headers["Authorization"] = f"Bearer {self.config.token}"

        req = urllib.request.Request(
            endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.config.timeout_s) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:200]
            raise RuntimeError(f"RAG Manager HTTP {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(
                f"RAG Manager unreachable at {self.config.server_url}: {exc.reason}"
            ) from exc

        parsed = json.loads(raw) if raw.strip() else {}
        if not isinstance(parsed, dict):
            return {"content": str(parsed), "sources": []}

        hits = parsed.get("results") or parsed.get("hits") or parsed.get("chunks") or []
        if isinstance(hits, list) and hits:
            content, sources = _format_hit_content(hits)
            summaries = parsed.get("summaries")
            if isinstance(summaries, list) and summaries:
                summary_blocks = [
                    f"[RAPTOR L{item.get('level', 0)}] {item.get('title', '')}\n"
                    f"{item.get('summary_text', '')}".strip()
                    for item in summaries
                    if isinstance(item, dict)
                ]
                if summary_blocks:
                    content = "\n\n".join(summary_blocks) + "\n\n" + content
            return {"content": content, "sources": sources}

        content = str(parsed.get("content") or parsed.get("answer") or "").strip()
        raw_sources = parsed.get("sources")
        sources = raw_sources if isinstance(raw_sources, list) else []
        return {"content": content, "sources": sources}

    async def retrieve(
        self,
        query: str,
        *,
        mode: str = DEFAULT_MODE,
        top_k: int = 8,
        cluster: str | None = None,
        domain: str | None = None,
    ) -> dict[str, Any]:
        return await asyncio.to_thread(
            self._post_retrieve_sync,
            query,
            mode=mode,
            top_k=top_k,
            cluster=cluster,
            domain=domain,
        )

    def kg_status_sync(self, *, include_probes: bool = False) -> dict[str, Any]:
        """Fetch live Summary-First KG coverage and pipeline state from RAG Manager."""
        endpoint = (
            f"{self.config.server_url}/v1/kg/status"
            f"?include_probes={'true' if include_probes else 'false'}"
        )
        headers = {
            "Accept": "application/json",
            "X-Pentagram-Client": "deepTutor",
        }
        if self.config.token:
            headers["Authorization"] = f"Bearer {self.config.token}"
        req = urllib.request.Request(endpoint, headers=headers, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=self.config.timeout_s) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:200]
            raise RuntimeError(f"RAG Manager HTTP {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(
                f"RAG Manager unreachable at {self.config.server_url}: {exc.reason}"
            ) from exc
        parsed = json.loads(raw) if raw.strip() else {}
        return parsed if isinstance(parsed, dict) else {"ok": False}

    async def kg_status(self, *, include_probes: bool = False) -> dict[str, Any]:
        return await asyncio.to_thread(self.kg_status_sync, include_probes=include_probes)


def describe_rag_manager_pipeline() -> dict[str, Any]:
    """Metadata dict appended to ``list_pipelines()`` for the provider picker."""
    url = get_service_url("ragManager", DEFAULT_RAG_MANAGER_URL)
    return {
        "id": RAG_MANAGER_PROVIDER,
        "name": "RAG Manager (Pentagram)",
        "description": (
            "Cross-app multimodal retrieval offloaded to local RAG Manager "
            f"({url}). No duplicate files or embeddings; preserves xref_id provenance."
        ),
        "configured": True,
        "requires_api_key": False,
        "modes": list(SUPPORTED_MODES),
        "default_mode": DEFAULT_MODE,
    }


class RagManagerPipeline:
    """Query the local Pentagram RAG Manager on behalf of a connected KB."""

    def __init__(
        self,
        kb_base_dir: str | None = None,
        *,
        client_factory: Callable[[RagManagerConfig], Any] | None = None,
        entry_loader: Callable[[str | None, str], dict[str, Any]] | None = None,
        **_: Any,
    ) -> None:
        self.logger = logging.getLogger(__name__)
        self.kb_base_dir = kb_base_dir
        self._client_factory = client_factory
        self._entry_loader = entry_loader

    def _load_entry(self, kb_name: str) -> dict[str, Any]:
        if self._entry_loader is not None:
            return self._entry_loader(self.kb_base_dir, kb_name)
        from deeptutor.runtime.home import get_runtime_data_root
        from deeptutor.services.rag.provider_binding import load_kb_config_entry

        base = self.kb_base_dir or str(get_runtime_data_root() / "knowledge_bases")
        return load_kb_config_entry(base, kb_name) or {}

    def _client(self, config: RagManagerConfig) -> Any:
        if self._client_factory is not None:
            return self._client_factory(config)
        return RagManagerClient(config)

    async def search(self, query: str, kb_name: str, **kwargs: Any) -> dict[str, Any]:
        try:
            config = config_from_entry(self._load_entry(kb_name))
        except RagManagerNotConfiguredError as exc:
            return self._error_result(query, exc, error_type="not_configured")

        mode = str(kwargs.get("mode") or DEFAULT_MODE).strip().lower()
        if mode not in SUPPORTED_MODES:
            mode = DEFAULT_MODE
        try:
            top_k = max(1, min(50, int(kwargs.get("top_k") or 8)))
        except (TypeError, ValueError):
            top_k = 8

        cluster = str(kwargs.get("cluster") or "").strip() or None
        domain = str(kwargs.get("domain") or "").strip() or None
        retrieve_kwargs: dict[str, Any] = {"mode": mode, "top_k": top_k}
        if cluster is not None:
            retrieve_kwargs["cluster"] = cluster
        if domain is not None:
            retrieve_kwargs["domain"] = domain

        try:
            result = await self._client(config).retrieve(query, **retrieve_kwargs)
        except Exception as exc:
            self.logger.warning("RAG Manager search failed for '%s': %s", kb_name, exc)
            return self._error_result(query, exc, error_type="retrieval_error")

        content = str(result.get("content") or "")
        return {
            "query": query,
            "answer": content,
            "content": content,
            "sources": result.get("sources") or [],
            "provider": RAG_MANAGER_PROVIDER,
            "mode": mode,
        }

    def _error_result(self, query: str, exc: Exception, *, error_type: str) -> dict[str, Any]:
        return {
            "query": query,
            "answer": str(exc),
            "content": "",
            "sources": [],
            "provider": RAG_MANAGER_PROVIDER,
            "error_type": error_type,
        }

    async def initialize(self, kb_name: str, file_paths: list[str], **kwargs: Any) -> bool:
        raise RuntimeError(
            "RAG Manager knowledge bases are indexed by RAG Manager; "
            "DeepTutor does not duplicate or build their index."
        )

    async def add_documents(self, kb_name: str, file_paths: list[str], **kwargs: Any) -> bool:
        return await self.initialize(kb_name, file_paths, **kwargs)

    async def delete(self, kb_name: str, **kwargs: Any) -> bool:
        # Pointer-only KB: never delete collections inside RAG Manager.
        return True
