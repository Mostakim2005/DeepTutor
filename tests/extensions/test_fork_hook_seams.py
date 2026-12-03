"""Unit tests for Zone 1 surgical # [FORK-HOOK] seams."""

from __future__ import annotations

from pydantic import ValidationError
import pytest

from deeptutor.capabilities.audio_overview.pipeline import AudioOverviewScript, ScriptSegment
from deeptutor.core.context import UnifiedContext


def test_audio_overview_default_two_speaker_backwards_compatible() -> None:
    script = AudioOverviewScript(
        title="Default Two Voice",
        segments=[
            ScriptSegment(speaker="host", text="Welcome back."),
            ScriptSegment(speaker="expert", text="Glad to be here."),
        ],
    )
    assert script.speakers == []

    with pytest.raises(ValidationError, match="must be spoken by expert"):
        AudioOverviewScript(
            title="Bad Alternating",
            segments=[
                ScriptSegment(speaker="host", text="Line 1."),
                ScriptSegment(speaker="host", text="Line 2."),
            ],
        )


def test_audio_overview_multi_speaker_fork_hook() -> None:
    script = AudioOverviewScript(
        title="Four Speaker Panel",
        speakers=["host", "alice", "bob", "carol"],
        segments=[
            ScriptSegment(speaker="host", text="Intro."),
            ScriptSegment(speaker="alice", text="First point."),
            ScriptSegment(speaker="bob", text="Counterpoint."),
            ScriptSegment(speaker="carol", text="Synthesis."),
        ],
    )
    assert script.speakers == ["host", "alice", "bob", "carol"]

    # Rejects >4 speakers
    with pytest.raises(ValidationError, match="1 to 4 unique speakers"):
        AudioOverviewScript(
            title="Too Many",
            speakers=["a", "b", "c", "d", "e"],
            segments=[
                ScriptSegment(speaker="a", text="One."),
                ScriptSegment(speaker="b", text="Two."),
            ],
        )

    # Rejects segment speaker not in configured list
    with pytest.raises(ValidationError, match="not in configured speakers"):
        AudioOverviewScript(
            title="Unknown Speaker",
            speakers=["host", "alice"],
            segments=[
                ScriptSegment(speaker="host", text="One."),
                ScriptSegment(speaker="intruder", text="Two."),
            ],
        )


def test_unified_context_notebook_sources_hook() -> None:
    ctx = UnifiedContext(session_id="s1", user_message="hello")
    assert ctx.notebook_source_context == []
    ctx.notebook_source_context.append({"source_id": "yt-1", "mode": "summary"})
    assert ctx.notebook_source_context == [{"source_id": "yt-1", "mode": "summary"}]
