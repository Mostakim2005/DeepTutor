"""Pure Python port of LearnHarness ``src/core/coverage.ts``.

Design invariants preserved verbatim from LearnHarness:
- Teacher prose ONLY is visible to coverage (assistant text blocks).
- Learner messages, tool calls/results, markers, and empty blocks yield ``[]``
  and are completely invisible to coverage.
- Fingerprints are SHA-256 of canonical JSON ``[role, view_lines]``.
- ``batch_runs`` greedily fills consecutive uncovered slots oldest-first without
  ever splitting a message; a single over-budget message rides alone.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import hashlib
import json
import math
from typing import Any


@dataclass(frozen=True, slots=True)
class CoverageEntry:
    """Append-only ledger record marking a message fingerprint as extracted."""

    chat_id: str
    fp: str


@dataclass(frozen=True, slots=True)
class CoverageSlot:
    """Coverage-relevant projection of a single message."""

    message_id: str
    fp: str
    tokens: int


@dataclass(frozen=True, slots=True)
class CoverageSummary:
    """Derived coverage state for a transcript."""

    slots: tuple[CoverageSlot, ...]
    uncovered: tuple[int, ...]
    covered_tokens: int
    uncovered_tokens: int
    covered_count: int
    uncovered_count: int


def message_view_lines(message: Mapping[str, Any]) -> list[str]:
    """Extract teacher-prose view lines for a single message.

    Only ``role == "assistant"`` text blocks are included. User messages,
    tool results, markers, and non-text blocks return ``[]``.
    """
    if message.get("role") != "assistant":
        return []
    mid = str(message.get("id", ""))
    content = message.get("content")
    lines: list[str] = []
    if isinstance(content, str):
        text = content.strip()
        if text:
            lines.append(f"TEACHER [{mid}] {text}")
    elif isinstance(content, Sequence):
        for block in content:
            if isinstance(block, Mapping) and block.get("type") == "text":
                raw = block.get("text")
                if isinstance(raw, str) and raw.strip():
                    lines.append(f"TEACHER [{mid}] {raw.strip()}")
    return lines


def view_tokens(lines: Sequence[str]) -> int:
    """App-wide token estimate: ``ceil(len(joined) / 4)``."""
    if not lines:
        return 0
    return math.ceil(len("\n".join(lines)) / 4)


def message_fingerprint(message: Mapping[str, Any]) -> str:
    """SHA-256 fingerprint of ``[role, message_view_lines(message)]``."""
    payload = json.dumps(
        [message.get("role"), message_view_lines(message)],
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def coverage_slots(messages: Sequence[Mapping[str, Any]]) -> list[CoverageSlot]:
    """Fingerprint every message in a transcript in order."""
    out: list[CoverageSlot] = []
    for message in messages:
        lines = message_view_lines(message)
        out.append(
            CoverageSlot(
                message_id=str(message.get("id", "")),
                fp=message_fingerprint(message),
                tokens=view_tokens(lines),
            )
        )
    return out


def covered_set(entries: Sequence[CoverageEntry], chat_id: str) -> set[str]:
    """Return the set of covered fingerprints for ``chat_id``."""
    return {entry.fp for entry in entries if entry.chat_id == chat_id}


def coverage_of(
    messages: Sequence[Mapping[str, Any]],
    entries: Sequence[CoverageEntry],
    chat_id: str,
) -> CoverageSummary:
    """Derive uncovered slot indices and token totals for a transcript."""
    covered = covered_set(entries, chat_id)
    slots = tuple(coverage_slots(messages))
    uncovered: list[int] = []
    covered_tokens = 0
    uncovered_tokens = 0
    visible_count = 0

    for idx, slot in enumerate(slots):
        if slot.tokens == 0:
            continue
        visible_count += 1
        if slot.fp in covered:
            covered_tokens += slot.tokens
        else:
            uncovered.append(idx)
            uncovered_tokens += slot.tokens

    return CoverageSummary(
        slots=slots,
        uncovered=tuple(uncovered),
        covered_tokens=covered_tokens,
        uncovered_tokens=uncovered_tokens,
        covered_count=visible_count - len(uncovered),
        uncovered_count=len(uncovered),
    )


def batch_runs(
    slots: Sequence[CoverageSlot],
    uncovered: Sequence[int],
    budget: int,
) -> list[list[CoverageSlot]]:
    """Batch uncovered slots into token-budgeted runs without splitting messages.

    A single slot larger than ``budget`` rides alone in its own batch.
    """
    if budget <= 0 or not uncovered:
        return []
    runs: list[list[CoverageSlot]] = []
    current: list[CoverageSlot] = []
    current_tokens = 0

    for idx in uncovered:
        slot = slots[idx]
        if current and current_tokens + slot.tokens > budget:
            runs.append(current)
            current = [slot]
            current_tokens = slot.tokens
        else:
            current.append(slot)
            current_tokens += slot.tokens

    if current:
        runs.append(current)
    return runs
