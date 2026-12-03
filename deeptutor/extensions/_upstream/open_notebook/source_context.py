"""Pure, zero-DB 3-state (``off`` / ``summary`` / ``full``) source context builder.

Deterministic token-budget assembly:
- ``off`` sources are skipped completely.
- ``summary`` sources inject ``summary_text``.
- ``full`` sources inject ``full_text``; if ``full_text`` exceeds the remaining
  token budget and ``summary_text`` fits, the source is cleanly downgraded to
  ``summary`` and recorded in ``downgraded_to_summary``.
- If even the chosen text exceeds the remaining token budget, the source is
  omitted and recorded in ``omitted_sources`` (zero silent truncation).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
import math
from typing import Literal

SourceContextMode = Literal["off", "summary", "full"]


@dataclass(frozen=True, slots=True)
class SourceContextItem:
    """One notebook source with its learner-selected 3-state context mode."""

    source_id: str
    title: str
    mode: SourceContextMode
    summary_text: str = ""
    full_text: str = ""
    url: str = ""


@dataclass(frozen=True, slots=True)
class AssembledSourceContext:
    """Deterministic prompt block + explicit accounting of downgrades/omissions."""

    rendered_text: str
    included_sources: tuple[str, ...]
    downgraded_to_summary: tuple[str, ...]
    omitted_sources: tuple[str, ...]
    total_tokens: int


def estimate_tokens(text: str) -> int:
    """Deterministic chars/4 ceiling token estimate."""
    if not text:
        return 0
    return math.ceil(len(text) / 4)


def _format_block(item: SourceContextItem, effective_mode: Literal["summary", "full"], body: str) -> str:
    header = f"### Source [{item.source_id}]: {item.title} ({effective_mode})"
    if item.url:
        header = f"{header}\nURL: {item.url}"
    return f"{header}\n{body.strip()}"


def assemble_source_context(
    items: Sequence[SourceContextItem],
    *,
    max_tokens: int,
) -> AssembledSourceContext:
    """Assemble 3-state source context blocks within ``max_tokens``."""
    if max_tokens <= 0:
        omitted = tuple(item.source_id for item in items if item.mode != "off")
        return AssembledSourceContext(
            rendered_text="",
            included_sources=(),
            downgraded_to_summary=(),
            omitted_sources=omitted,
            total_tokens=0,
        )

    blocks: list[str] = []
    included: list[str] = []
    downgraded: list[str] = []
    omitted: list[str] = []
    used_tokens = 0

    for item in items:
        if item.mode == "off":
            continue

        remaining = max_tokens - used_tokens
        if item.mode == "full":
            full_body = item.full_text.strip()
            summary_body = item.summary_text.strip()
            if full_body:
                full_block = _format_block(item, "full", full_body)
                full_tokens = estimate_tokens(full_block)
                if full_tokens <= remaining:
                    blocks.append(full_block)
                    included.append(item.source_id)
                    used_tokens += full_tokens
                    continue
            if summary_body:
                summary_block = _format_block(item, "summary", summary_body)
                summary_tokens = estimate_tokens(summary_block)
                if summary_tokens <= remaining:
                    blocks.append(summary_block)
                    included.append(item.source_id)
                    downgraded.append(item.source_id)
                    used_tokens += summary_tokens
                    continue
            omitted.append(item.source_id)
        else:
            summary_body = item.summary_text.strip()
            if not summary_body:
                omitted.append(item.source_id)
                continue
            summary_block = _format_block(item, "summary", summary_body)
            summary_tokens = estimate_tokens(summary_block)
            if summary_tokens <= remaining:
                blocks.append(summary_block)
                included.append(item.source_id)
                used_tokens += summary_tokens
            else:
                omitted.append(item.source_id)

    return AssembledSourceContext(
        rendered_text="\n\n".join(blocks),
        included_sources=tuple(included),
        downgraded_to_summary=tuple(downgraded),
        omitted_sources=tuple(omitted),
        total_tokens=used_tokens,
    )
