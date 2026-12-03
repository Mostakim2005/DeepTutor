"""Bridge ``UnifiedContext.notebook_source_context`` into Zone 3a ``assemble_source_context``."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from deeptutor.core.context import UnifiedContext
from deeptutor.extensions._upstream.open_notebook import (
    AssembledSourceContext,
    SourceContextItem,
    SourceContextMode,
    assemble_source_context,
)

DEFAULT_NOTEBOOK_SOURCE_MAX_TOKENS = 8_000
_VALID_MODES: frozenset[str] = frozenset({"off", "summary", "full"})


def _normalize_mode(raw: Any) -> SourceContextMode:
    mode = str(raw or "off").strip().lower()
    if mode == "insights":
        return "summary"
    if mode in _VALID_MODES:
        return mode  # type: ignore[return-value]
    return "off"


def items_from_context_entries(entries: Sequence[Mapping[str, Any]]) -> list[SourceContextItem]:
    """Convert raw ``notebook_source_context`` dicts into Zone 3a ``SourceContextItem``s."""
    items: list[SourceContextItem] = []
    for idx, entry in enumerate(entries, start=1):
        if not isinstance(entry, Mapping):
            continue
        source_id = str(entry.get("source_id") or entry.get("id") or f"source-{idx}").strip()
        title = str(entry.get("title") or source_id).strip()
        mode = _normalize_mode(entry.get("mode"))
        summary_text = str(
            entry.get("summary_text") or entry.get("summary") or entry.get("insight") or ""
        )
        full_text = str(entry.get("full_text") or entry.get("content") or "")
        url = str(entry.get("url") or "").strip()
        items.append(
            SourceContextItem(
                source_id=source_id,
                title=title,
                mode=mode,
                summary_text=summary_text,
                full_text=full_text,
                url=url,
            )
        )
    return items


def inject_notebook_sources_into_context(
    context: UnifiedContext,
    *,
    max_tokens: int = DEFAULT_NOTEBOOK_SOURCE_MAX_TOKENS,
) -> AssembledSourceContext | None:
    """Assemble 3-state notebook sources and append them to ``context.source_manifest``.

    Safe no-op when ``context.notebook_source_context`` is empty. Records
    assembly accounting in ``context.metadata["notebook_source_assembly"]``.
    """
    raw_entries = getattr(context, "notebook_source_context", None) or []
    if not raw_entries:
        return None

    items = items_from_context_entries(raw_entries)
    result = assemble_source_context(items, max_tokens=max_tokens)
    context.metadata["notebook_source_assembly"] = {
        "included_sources": list(result.included_sources),
        "downgraded_to_summary": list(result.downgraded_to_summary),
        "omitted_sources": list(result.omitted_sources),
        "total_tokens": result.total_tokens,
    }
    if result.rendered_text:
        block = f"[Notebook Sources]\n{result.rendered_text}"
        existing = (context.source_manifest or "").strip()
        if "[Notebook Sources]" not in existing:
            context.source_manifest = f"{existing}\n\n{block}" if existing else block
    return result
