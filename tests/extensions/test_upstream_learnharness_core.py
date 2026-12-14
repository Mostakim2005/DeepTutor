"""Edge-case unit tests for Zone 3b LearnHarness pure core port."""

from __future__ import annotations

import pytest

from deeptutor.extensions._upstream.learnharness import (
    COMPACTION_RESERVE_TOKENS,
    DEFAULT_COMPACTION_THRESHOLD_TOKENS,
    CoverageEntry,
    PlanEdge,
    PlanNode,
    PlanTree,
    batch_runs,
    calculate_context_tokens,
    coverage_of,
    derive_plan_statuses,
    derived_node_status,
    effective_compaction_threshold,
    estimate_context_tokens,
    estimate_message_tokens,
    last_assistant_usage_index,
    message_fingerprint,
    message_view_lines,
    parse_mermaid_plan,
    select_compaction_cut,
    topological_order,
    validate_plan_tree,
)


class TestPlanTreeAndStatuses:
    def test_valid_dag_and_topological_order(self) -> None:
        tree = PlanTree(
            nodes=(
                PlanNode("a", "Limits"),
                PlanNode("b", "Derivatives"),
                PlanNode("c", "Chain Rule"),
            ),
            edges=(PlanEdge("a", "b"), PlanEdge("b", "c")),
        )
        validate_plan_tree(tree)
        assert topological_order(tree) == ["a", "b", "c"]

    def test_rejects_self_loop_and_cycles(self) -> None:
        self_loop = PlanTree(
            nodes=(PlanNode("a", "A"),),
            edges=(PlanEdge("a", "a"),),
        )
        with pytest.raises(ValueError, match="Self-loop"):
            validate_plan_tree(self_loop)

        cycle = PlanTree(
            nodes=(PlanNode("a", "A"), PlanNode("b", "B"), PlanNode("c", "C")),
            edges=(PlanEdge("a", "b"), PlanEdge("b", "c"), PlanEdge("c", "a")),
        )
        with pytest.raises(ValueError, match="Cycle detected"):
            validate_plan_tree(cycle)

    def test_rejects_dangling_edge_and_duplicate_ids(self) -> None:
        dangling = PlanTree(
            nodes=(PlanNode("a", "A"),),
            edges=(PlanEdge("a", "missing"),),
        )
        with pytest.raises(ValueError, match="Dangling"):
            validate_plan_tree(dangling)

        dup = PlanTree(nodes=(PlanNode("a", "A"), PlanNode("a", "A2")))
        with pytest.raises(ValueError, match="Duplicate"):
            validate_plan_tree(dup)

    def test_parse_mermaid_plan(self) -> None:
        mermaid = """
        ```mermaid
        graph TD
            limits["Limits"] --> deriv["Derivatives"]
            deriv --> chain["Chain Rule"]
        ```
        """
        tree = parse_mermaid_plan(mermaid, version=2)
        assert tree.version == 2
        assert topological_order(tree) == ["limits", "deriv", "chain"]

    def test_derive_plan_statuses_collapse_unknown_and_revisit(self) -> None:
        tree = PlanTree(
            nodes=(PlanNode("a", "A"), PlanNode("b", "B"), PlanNode("c", "C")),
            edges=(PlanEdge("a", "b"), PlanEdge("b", "c")),
        )
        # Consecutive duplicates collapse; unknown node ignored; revisit a->b->a
        statuses = derive_plan_statuses(
            tree,
            [
                {"nodeId": "a"},
                {"nodeId": "a"},
                {"nodeId": "unknown"},
                {"nodeId": "b"},
                {"nodeId": "a"},
            ],
        )
        assert statuses.current == "a"
        assert statuses.visited == frozenset({"a", "b"})
        assert derived_node_status(statuses, "a") == "current"
        assert derived_node_status(statuses, "b") == "visited"
        assert derived_node_status(statuses, "c") == "upcoming"


class TestCoverage:
    def test_teacher_prose_only_visibility_and_fingerprints(self) -> None:
        messages = [
            {"id": "m1", "role": "user", "content": "Explain chain rule"},
            {
                "id": "m2",
                "role": "assistant",
                "content": [
                    {"type": "toolCall", "name": "quiz", "arguments": {"nodeId": "a"}},
                    {"type": "text", "text": "The chain rule composes derivatives."},
                ],
            },
            {"id": "m3", "role": "toolResult", "content": "ignored tool output"},
        ]
        assert message_view_lines(messages[0]) == []
        assert message_view_lines(messages[1]) == [
            "TEACHER [m2] The chain rule composes derivatives."
        ]
        assert message_view_lines(messages[2]) == []

        fp = message_fingerprint(messages[1])
        summary_uncovered = coverage_of(messages, [], "chat-1")
        assert summary_uncovered.uncovered == (1,)
        assert summary_uncovered.uncovered_count == 1
        assert summary_uncovered.covered_count == 0

        summary_covered = coverage_of(messages, [CoverageEntry("chat-1", fp)], "chat-1")
        assert summary_covered.uncovered == ()
        assert summary_covered.covered_count == 1

    def test_batch_runs_never_splits_over_budget_message(self) -> None:
        messages = [
            {"id": "m1", "role": "assistant", "content": "a" * 400},
            {"id": "m2", "role": "assistant", "content": "b" * 40},
            {"id": "m3", "role": "assistant", "content": "c" * 40},
        ]
        summary = coverage_of(messages, [], "chat-1")
        runs = batch_runs(summary.slots, summary.uncovered, budget=50)
        assert len(runs) == 2
        assert [s.message_id for s in runs[0]] == ["m1"]
        assert [s.message_id for s in runs[1]] == ["m2", "m3"]


class TestCompaction:
    def test_usage_anchored_and_stops_at_compaction_marker(self) -> None:
        messages = [
            {"id": "m1", "role": "assistant", "content": "old", "usage": {"totalTokens": 50_000}},
            {"id": "c1", "role": "custom", "customType": "compaction", "content": "summary text"},
            {"id": "m2", "role": "user", "content": "next question"},
        ]
        # Must NOT trust usage captured before the compaction marker
        assert last_assistant_usage_index(messages) is None
        est = estimate_context_tokens(messages)
        assert est < 1_000

        # Valid assistant usage AFTER compaction marker becomes the anchor
        messages.append(
            {
                "id": "m3",
                "role": "assistant",
                "content": "answer",
                "usage": {"input": 1000, "output": 200},
            }
        )
        messages.append({"id": "m4", "role": "user", "content": "x" * 40})
        assert last_assistant_usage_index(messages) == 3
        assert estimate_context_tokens(messages) == 1210

    def test_skips_aborted_and_zero_usage_and_handles_images(self) -> None:
        messages = [
            {"id": "m1", "role": "assistant", "content": "ok", "usage": {"totalTokens": 500}},
            {
                "id": "m2",
                "role": "assistant",
                "content": "err",
                "stopReason": "error",
                "usage": {"totalTokens": 9999},
            },
            {"id": "m3", "role": "assistant", "content": "zero", "usage": {"totalTokens": 0}},
        ]
        assert last_assistant_usage_index(messages) == 0
        assert calculate_context_tokens({"input": 10, "output": 5, "cacheRead": 3}) == 18

        img_msg = {"role": "user", "content": [{"type": "image"}, {"type": "text", "text": "hi"}]}
        assert estimate_message_tokens(img_msg) == 1201

    def test_threshold_and_cut_selection(self) -> None:
        assert effective_compaction_threshold(128_000) == 128_000 - COMPACTION_RESERVE_TOKENS
        assert effective_compaction_threshold(1_000_000) == DEFAULT_COMPACTION_THRESHOLD_TOKENS

        msgs = [
            {"id": f"m{i}", "role": "user", "content": "a" * 400}
            for i in range(10)
        ]
        cut = select_compaction_cut(msgs, keep_recent_tokens=250)
        assert cut == 7

    def test_user_content_to_summary_text_multimodal(self) -> None:
        from deeptutor.extensions._upstream.learnharness.compaction import (
            user_content_to_summary_text,
        )

        assert user_content_to_summary_text("plain text") == "plain text"
        assert user_content_to_summary_text(None) == ""
        assert (
            user_content_to_summary_text(
                [
                    "lead",
                    {"type": "text", "text": "body"},
                    {"type": "image", "data": "..."},
                    {"type": "text", "text": ""},
                ]
            )
            == "lead\nbody\n[image]"
        )
