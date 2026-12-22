"""Pure Python port of LearnHarness ``src/core/compaction.ts``.

Design invariants preserved verbatim from LearnHarness:
- Usage-anchored token estimation: anchor on the newest valid provider-reported
  assistant usage, adding ``chars/4`` only for messages appended after it.
- The usage scan STOPS at the newest compaction marker (never trust usage
  captured before a later compaction).
- Never ``json.dumps`` whole message records (avoids ~3x scaffolding inflation).
- Fixed ``ESTIMATED_IMAGE_CHARS = 4_800`` allowance per image block.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import json
import math
from typing import Any

KEEP_RECENT_TOKENS = 20_000
COMPACTION_RESERVE_TOKENS = 16_384
DEFAULT_COMPACTION_THRESHOLD_TOKENS = 150_000
ESTIMATED_IMAGE_CHARS = 4_800


_NON_CUT_CUSTOM_TYPES = frozenset({"compaction", "plan-block", "problem-dismissed"})


def is_failed_assistant(message: Mapping[str, Any]) -> bool:
    """Return True when ``message`` is an assistant turn that ended in error or abort."""
    if message.get("role") != "assistant":
        return False
    stop_reason = message.get("stopReason") or message.get("stop_reason")
    return stop_reason in {"error", "aborted"}


def _is_cut_candidate(message: Mapping[str, Any]) -> bool:
    """Return True when ``message`` is a valid compaction cut boundary."""
    if is_failed_assistant(message):
        return False
    role = message.get("role")
    if role == "custom":
        ctype = message.get("customType") or message.get("custom_type")
        return ctype not in _NON_CUT_CUSTOM_TYPES
    return role in {"user", "assistant"}


def is_compaction_marker(message: Mapping[str, Any]) -> bool:
    """Return True if ``message`` is a LearnHarness compaction marker."""
    return (
        message.get("role") == "custom"
        and (
            message.get("customType") == "compaction"
            or message.get("custom_type") == "compaction"
        )
    )


def calculate_context_tokens(usage: Mapping[str, Any] | None) -> int:
    """Compute context tokens from a provider-reported usage mapping."""
    if not usage:
        return 0
    total = usage.get("totalTokens") or usage.get("total_tokens")
    if isinstance(total, int) and total > 0:
        return total
    parts = (
        usage.get("input") or usage.get("input_tokens") or 0,
        usage.get("output") or usage.get("output_tokens") or 0,
        usage.get("cacheRead") or usage.get("cache_read") or 0,
        usage.get("cacheWrite") or usage.get("cache_write") or 0,
    )
    return sum(v for v in parts if isinstance(v, int) and v > 0)


def _text_chars_of_content(content: Any) -> int:
    if isinstance(content, str):
        return len(content)
    if not isinstance(content, Sequence):
        return 0
    chars = 0
    for block in content:
        if isinstance(block, str):
            chars += len(block)
        elif isinstance(block, Mapping):
            btype = block.get("type")
            if btype == "image":
                chars += ESTIMATED_IMAGE_CHARS
            elif btype == "text":
                text = block.get("text")
                if isinstance(text, str):
                    chars += len(text)
    return chars


def estimate_message_tokens(message: Mapping[str, Any]) -> int:
    """Estimate tokens for one message without serializing record scaffolding."""
    role = message.get("role")
    content = message.get("content")
    chars = 0
    if role == "assistant":
        if isinstance(content, str):
            chars += len(content)
        elif isinstance(content, Sequence):
            for block in content:
                if not isinstance(block, Mapping):
                    continue
                btype = block.get("type")
                if btype == "text":
                    chars += len(str(block.get("text") or ""))
                elif btype == "thinking":
                    chars += len(str(block.get("thinking") or ""))
                elif btype == "toolCall":
                    chars += len(str(block.get("name") or ""))
                    chars += len(json.dumps(block.get("arguments") or {}, separators=(",", ":")))
    else:
        chars += _text_chars_of_content(content)
        if role == "system":
            sections = message.get("sections")
            if isinstance(sections, Mapping):
                for section in sections.values():
                    if isinstance(section, str):
                        chars += len(section)
    return math.ceil(chars / 4)


def last_assistant_usage_index(messages: Sequence[Mapping[str, Any]]) -> int | None:
    """Index of the newest assistant message with valid usage after the latest compaction."""
    for idx in range(len(messages) - 1, -1, -1):
        msg = messages[idx]
        if is_compaction_marker(msg):
            return None
        if msg.get("role") != "assistant" or is_failed_assistant(msg):
            continue
        if calculate_context_tokens(msg.get("usage")) > 0:
            return idx
    return None


def estimate_context_tokens(messages: Sequence[Mapping[str, Any]]) -> int:
    """Usage-anchored context token estimate (chars/4 only after the anchor)."""
    anchor = last_assistant_usage_index(messages)
    if anchor is not None:
        base = calculate_context_tokens(messages[anchor].get("usage"))
        tail = sum(estimate_message_tokens(m) for m in messages[anchor + 1 :])
        return base + tail

    # No valid usage anchor after the newest compaction marker: estimate from
    # the newest compaction marker onward.
    start = 0
    for idx in range(len(messages) - 1, -1, -1):
        if is_compaction_marker(messages[idx]):
            start = idx
            break
    return sum(estimate_message_tokens(m) for m in messages[start:])


def effective_compaction_threshold(
    context_window: int,
    settings_threshold: int = DEFAULT_COMPACTION_THRESHOLD_TOKENS,
) -> int:
    """Compute effective trigger threshold: ``min(settings, window - reserve)``."""
    return min(settings_threshold, max(0, context_window - COMPACTION_RESERVE_TOKENS))


def select_compaction_cut(
    messages: Sequence[Mapping[str, Any]],
    keep_recent_tokens: int = KEEP_RECENT_TOKENS,
) -> int:
    """Select the index of ``first_kept_message`` preserving ~``keep_recent_tokens``.

    Never cuts before the newest compaction marker and never past the last message.
    """
    if not messages:
        return 0

    floor_idx = 0
    for idx in range(len(messages) - 1, -1, -1):
        if is_compaction_marker(messages[idx]):
            floor_idx = idx + 1
            break

    if floor_idx >= len(messages):
        return len(messages) - 1

    points = [idx for idx in range(floor_idx, len(messages)) if _is_cut_candidate(messages[idx])]
    if not points:
        return floor_idx

    accumulated = 0
    cut = points[0]
    for idx in range(len(messages) - 1, floor_idx - 1, -1):
        msg = messages[idx]
        if not _is_cut_candidate(msg):
            continue
        tokens = estimate_message_tokens(msg)
        if tokens == 0:
            continue
        accumulated += tokens
        cut = idx
        if accumulated >= keep_recent_tokens:
            break
    return cut


def user_content_to_summary_text(content: Any) -> str:
    """Serialize learner message content (string or multimodal blocks) for compaction summaries."""
    if isinstance(content, str):
        return content
    if not isinstance(content, Sequence):
        return ""
    parts: list[str] = []
    for block in content:
        if isinstance(block, str):
            if block:
                parts.append(block)
        elif isinstance(block, Mapping):
            btype = block.get("type")
            if btype == "text" and isinstance(block.get("text"), str) and block["text"]:
                parts.append(block["text"])
            elif btype == "image":
                parts.append("[image]")
    return "\n".join(parts)
