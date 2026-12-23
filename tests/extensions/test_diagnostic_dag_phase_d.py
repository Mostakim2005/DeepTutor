"""Phase D tests: LearnHarness Diagnostic DAG store, Measure->Plan->Teach->Practice loop, FSRS/Anki, and Mastery hook."""

from __future__ import annotations

from pathlib import Path

from deeptutor.capabilities.mastery.loop import MasteryLoopCapability
from deeptutor.core.context import UnifiedContext
from deeptutor.extensions._upstream.learnharness import (
    is_failed_assistant,
    message_fingerprint,
    select_compaction_cut,
)
from deeptutor.extensions.diagnostic_dag import (
    DiagnosticDagEngine,
    DiagnosticDagStore,
    diagnostic_dag_path,
    load_stage_prompt,
)


def test_store_mermaid_persistence_and_cycle_rejection(tmp_path: Path) -> None:
    store = DiagnosticDagStore(base_dir=tmp_path)
    expected_file = diagnostic_dag_path("stem-ws", base_dir=tmp_path)
    assert expected_file.name == "diagnostic_dag.json"

    state = store.set_plan_from_mermaid(
        "stem-ws",
        """
        ```mermaid
        graph TD
            limits["Limits"] --> deriv["Derivatives"]
            deriv --> chain["Chain Rule"]
        ```
        """,
    )
    assert expected_file.is_file()
    reloaded = store.load("stem-ws")
    assert reloaded.derived_view()["topological_order"] == ["limits", "deriv", "chain"]
    assert state.plan.version == 1

    try:
        store.set_plan_from_mermaid(
            "stem-ws",
            "graph TD\n    a --> b\n    b --> a\n",
        )
        raise AssertionError("Expected cycle rejection")
    except ValueError as exc:
        assert "Cycle detected" in str(exc)


def test_stage_transitions_quiz_statuses_coverage_and_compaction(tmp_path: Path) -> None:
    store = DiagnosticDagStore(base_dir=tmp_path)
    engine = DiagnosticDagEngine(store)

    # Cannot jump directly from measure to teach without planning
    try:
        engine.transition_stage("ws-1", "teach")
        raise AssertionError("Expected illegal transition error")
    except ValueError:
        pass

    state = engine.transition_stage(
        "ws-1",
        "plan",
        mermaid_plan='graph TD\n    a["Base"] --> b["Derived"]\n',
    )
    assert state.stage == "plan"

    state = engine.transition_stage("ws-1", "teach")
    assert state.stage == "teach"

    engine.record_quiz_step("ws-1", node_id="a", outcome="verified")
    state = engine.record_quiz_step("ws-1", node_id="b", outcome="in_progress")
    view = state.derived_view()
    statuses = {n["id"]: n["status"] for n in view["nodes"]}
    assert statuses == {"a": "visited", "b": "current"}

    messages = [
        {"id": "m1", "role": "user", "content": "Explain Base"},
        {"id": "m2", "role": "assistant", "content": "Base is unconditional."},
    ]
    cov_before = engine.check_coverage("ws-1", messages, "chat-1")
    assert cov_before["uncovered_count"] == 1
    fp = message_fingerprint(messages[1])
    assert engine.mark_covered("ws-1", "chat-1", [fp]) == 1
    cov_after = engine.check_coverage("ws-1", messages, "chat-1")
    assert cov_after["covered_count"] == 1
    assert cov_after["uncovered_count"] == 0

    big_messages = [{"id": f"m{i}", "role": "user", "content": "x" * 4000} for i in range(10)]
    compaction = engine.evaluate_compaction(
        big_messages, context_window=20_000, keep_recent_tokens=1_500
    )
    assert compaction["needs_compaction"] is True
    assert compaction["cut_index"] > 0


def test_practice_fsrs_and_anki_bank_handoff(tmp_path: Path) -> None:
    store = DiagnosticDagStore(base_dir=tmp_path)
    engine = DiagnosticDagEngine(store)
    engine.transition_stage("ws-2", "plan", mermaid_plan='graph TD\n    limits["Limits"]\n')
    engine.transition_stage("ws-2", "teach")

    result = engine.schedule_practice_review(
        "ws-2",
        node_id="limits",
        rating="good",
        now=1_700_000_000.0,
        cards=[{"front": "Define $\\lim_{x \\to a} f(x)$", "back": "$\\epsilon-\\delta$"}],
    )
    assert result["mastery"] == "verified"
    assert result["fsrs"]["fsrs_stability"] > 0
    assert result["practice_bank"]["count"] == 1
    assert "\\(\\epsilon-\\delta\\)" in result["practice_bank"]["cards"][0]["back"]
    assert "deeptutor://quiz/ws-2:limits" in result["practice_bank"]["deep_link"]


def test_mastery_loop_diagnostic_dag_fork_hook() -> None:
    for stage in ("measure", "plan", "teach", "practice"):
        assert len(load_stage_prompt(stage)) > 100

    cap = MasteryLoopCapability()
    ctx = UnifiedContext(
        session_id="s-dag",
        user_message="Teach me chain rule",
        metadata={
            "mastery_session_mode": "diagnostic_dag",
            "diagnostic_dag_stage": "measure",
            "diagnostic_dag_workspace_id": "test-ws",
        },
    )
    assert cap.is_active(ctx) is True
    block = cap.system_block(ctx, language="en", prompts={})
    assert block is not None
    assert block.name == "diagnostic_dag_mode"
    assert "stage=measure" in block.content
    assert "probe_done" in block.content
    assert "list_sessions" not in block.content
    assert "list_propositions" not in block.content


def test_compaction_skips_failed_and_aborted_assistant_turns() -> None:
    assert is_failed_assistant({"role": "assistant", "stopReason": "error"}) is True
    assert is_failed_assistant({"role": "assistant", "stop_reason": "aborted"}) is True
    assert is_failed_assistant({"role": "assistant", "stopReason": "stop"}) is False
    assert is_failed_assistant({"role": "user", "stopReason": "error"}) is False

    messages = [
        {"role": "user", "content": "a" * 400},
        {"role": "assistant", "content": "b" * 400, "stopReason": "stop"},
        {"role": "assistant", "content": "x" * 4000, "stopReason": "error"},
        {"role": "assistant", "content": "y" * 4000, "stop_reason": "aborted"},
        {"role": "user", "content": "c" * 400},
    ]
    # Failed/aborted assistant turns (indices 2, 3) must neither be selected as
    # the cut index nor count toward keep_recent_tokens.
    cut = select_compaction_cut(messages, keep_recent_tokens=150)
    assert cut == 1
