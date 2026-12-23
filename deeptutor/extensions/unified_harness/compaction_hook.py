"""Adapter hooking Zone 3b LearnHarness compaction into ``AgentLoop`` without breaking prompt caches.

Preserves:
1. Leading system/foundation prompt blocks (stable prompt-cache prefix).
2. Active probe/plan/status snapshot messages (never compacted away).
3. Multimodal user message content safely via ``user_content_to_summary_text``.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from deeptutor.extensions._upstream.learnharness.compaction import (
    effective_compaction_threshold,
    estimate_context_tokens,
    select_compaction_cut,
    user_content_to_summary_text,
)

DEFAULT_COMPACTION_CONTEXT_WINDOW = 128_000
DEFAULT_KEEP_RECENT_TOKENS = 20_000

_PRESERVED_SNIPPET_MARKERS = (
    "[Diagnostic DAG Mode",
    "[Runtime context:",
    "mastery_status_snapshot",
    "plan-block",
)


def _is_preserved_state_message(message: Mapping[str, Any]) -> bool:
    role = str(message.get("role") or "")
    if role == "custom":
        ctype = str(message.get("customType") or message.get("custom_type") or "")
        if ctype in {"plan-block", "compaction"}:
            return True
    if role == "system":
        text = str(message.get("content") or "")
        if any(marker in text for marker in _PRESERVED_SNIPPET_MARKERS):
            return True
    return False


def _leading_prefix_end(messages: list[dict[str, Any]]) -> int:
    """Keep leading system/foundation messages untouched for prompt-cache stability."""
    idx = 0
    while idx < len(messages) and messages[idx].get("role") == "system":
        idx += 1
    return idx


def _summarize_dropped_span(dropped: list[dict[str, Any]], *, max_chars: int = 2_400) -> str:
    lines: list[str] = []
    for msg in dropped:
        role = str(msg.get("role") or "message")
        text = user_content_to_summary_text(msg.get("content")).strip()
        if not text:
            continue
        compact = " ".join(text.split())
        if len(compact) > 220:
            compact = compact[:217] + "..."
        lines.append(f"- {role}: {compact}")
    body = "\n".join(lines)
    if len(body) > max_chars:
        body = body[: max_chars - 3] + "..."
    return (
        f"[Compacted earlier context ({len(dropped)} messages)]\n{body}"
        if body
        else (f"[Compacted earlier context ({len(dropped)} messages)]")
    )


def maybe_compact_messages(
    messages: list[dict[str, Any]],
    *,
    context_window: int = DEFAULT_COMPACTION_CONTEXT_WINDOW,
    keep_recent_tokens: int = DEFAULT_KEEP_RECENT_TOKENS,
    settings_threshold: int = 150_000,
) -> dict[str, Any]:
    """Compact ``messages`` in place when usage-anchored tokens reach the effective threshold."""
    if len(messages) <= 3:
        return {"compacted": False, "tokens_before": 0, "tokens_after": 0, "dropped_count": 0}

    tokens_before = estimate_context_tokens(messages)
    threshold = effective_compaction_threshold(
        context_window, settings_threshold=settings_threshold
    )
    if tokens_before < threshold or threshold <= 0:
        return {
            "compacted": False,
            "tokens_before": tokens_before,
            "tokens_after": tokens_before,
            "threshold": threshold,
            "dropped_count": 0,
        }

    prefix_end = _leading_prefix_end(messages)
    tail = messages[prefix_end:]
    cut_rel = select_compaction_cut(tail, keep_recent_tokens=keep_recent_tokens)
    cut_idx = prefix_end + cut_rel
    if cut_idx <= prefix_end:
        return {
            "compacted": False,
            "tokens_before": tokens_before,
            "tokens_after": tokens_before,
            "threshold": threshold,
            "dropped_count": 0,
        }

    dropped: list[dict[str, Any]] = []
    preserved_middle: list[dict[str, Any]] = []
    for msg in messages[prefix_end:cut_idx]:
        if _is_preserved_state_message(msg):
            preserved_middle.append(msg)
        else:
            dropped.append(msg)

    if not dropped:
        return {
            "compacted": False,
            "tokens_before": tokens_before,
            "tokens_after": tokens_before,
            "threshold": threshold,
            "dropped_count": 0,
        }

    compaction_marker: dict[str, Any] = {
        "role": "system",
        "customType": "compaction",
        "content": _summarize_dropped_span(dropped),
    }
    messages[:] = [
        *messages[:prefix_end],
        compaction_marker,
        *preserved_middle,
        *messages[cut_idx:],
    ]
    tokens_after = estimate_context_tokens(messages)
    return {
        "compacted": True,
        "tokens_before": tokens_before,
        "tokens_after": tokens_after,
        "threshold": threshold,
        "cut_index": cut_idx,
        "dropped_count": len(dropped),
    }
