"""Batch 3 tests: Enforcement levels, KST binary-search diagnostic, frontier gating, FIRe-lite FSRS, interleaver, and STEM verifier."""

from __future__ import annotations

import asyncio
from pathlib import Path
import time

import pytest

from deeptutor.extensions.unified_harness.diagnostic import (
    KstDiagnosticSession,
    frontier_unlocked_nodes,
    is_frontier_locked,
)
from deeptutor.extensions.unified_harness.enforcement import (
    DEFAULT_ENFORCEMENT_LEVEL,
    create_learning_enforcement_router,
    get_effective_enforcement_policy,
    load_enforcement_settings,
    save_enforcement_settings,
)
from deeptutor.extensions.unified_harness.fire_scheduler import FireRetentionScheduler
from deeptutor.extensions.unified_harness.interleaver import (
    build_error_remediation_drill,
    build_interleaved_batch,
)
from deeptutor.extensions.unified_harness.stem_verifier import verify_math_answer
from deeptutor.learning.models import (
    ErrorRecord,
    ErrorType,
    KnowledgePoint,
    KnowledgeType,
    LearningEvidence,
    LearningModule,
    LearningProgress,
    RepetitionState,
)
from deeptutor.learning.policy import next_objective
from deeptutor.learning.scheduler import (
    SpacedRepetitionScheduler,
    create_retention_scheduler,
    set_active_scheduler_class,
)


def _linear_dag_progress() -> LearningProgress:
    """a -> b -> c -> d -> e linear prerequisite DAG."""
    return LearningProgress(
        book_id="dag-1",
        modules=[
            LearningModule(
                id="m1",
                name="Chain",
                order=0,
                knowledge_points=[
                    KnowledgePoint(id="a", name="A", type=KnowledgeType.PROCEDURE, module_id="m1"),
                    KnowledgePoint(
                        id="b",
                        name="B",
                        type=KnowledgeType.PROCEDURE,
                        module_id="m1",
                        prerequisite_ids=["a"],
                    ),
                    KnowledgePoint(
                        id="c",
                        name="C",
                        type=KnowledgeType.PROCEDURE,
                        module_id="m1",
                        prerequisite_ids=["b"],
                    ),
                    KnowledgePoint(
                        id="d",
                        name="D",
                        type=KnowledgeType.PROCEDURE,
                        module_id="m1",
                        prerequisite_ids=["c"],
                    ),
                    KnowledgePoint(
                        id="e",
                        name="E",
                        type=KnowledgeType.PROCEDURE,
                        module_id="m1",
                        prerequisite_ids=["d"],
                    ),
                ],
            )
        ],
    )


def test_enforcement_settings_roundtrip_and_http(tmp_path: Path) -> None:
    cfg_path = tmp_path / "learning_enforcement.json"
    default_cfg = load_enforcement_settings(cfg_path)
    assert default_cfg["level"] == DEFAULT_ENFORCEMENT_LEVEL

    updated = save_enforcement_settings(
        {"level": "level_3_strict_exam", "overrides": {"hints_enabled": True}},
        settings_path=cfg_path,
    )
    assert updated["level"] == "level_3_strict_exam"
    assert updated["effective"]["fresh_surface_retest"] is True
    assert updated["effective"]["hints_enabled"] is True

    with pytest.raises(ValueError):
        save_enforcement_settings({"level": "bogus_level"}, settings_path=cfg_path)

    fastapi = pytest.importorskip("fastapi")
    testclient = pytest.importorskip("fastapi.testclient")
    app = fastapi.FastAPI()
    app.include_router(create_learning_enforcement_router(settings_path=cfg_path))
    client = testclient.TestClient(app)
    res = client.get("/api/settings/learning-enforcement")
    assert res.status_code == 200
    assert res.json()["level"] == "level_3_strict_exam"


def test_kst_binary_search_diagnostic_and_frontier_gating() -> None:
    progress = _linear_dag_progress()
    diag = KstDiagnosticSession.from_progress(progress)

    # First probe must pick middle node 'c' (splits 2 ancestors vs 2 descendants)
    assert diag.next_probe_node() == "c"
    res_pass = diag.record_outcome("c", passed=True)
    assert sorted(res_pass["inferred_mastered"]) == ["a", "b"]

    # Next probe splits {d, e}
    nxt = diag.next_probe_node()
    assert nxt in {"d", "e"}
    res_fail = diag.record_outcome("d", passed=False)
    assert res_fail["inferred_gaps"] == ["e"] or diag.states["e"] == "inferred_gap"
    fc = diag.floor_and_ceiling()
    assert fc["mastered_floor"] == ["c"]
    assert fc["gap_ceiling"] == ["d"]

    # Frontier gating in policy.next_objective
    progress2 = _linear_dag_progress()
    # Put 'e' first visually while 'a' is unmastered -> frontier lock skips 'e' and returns 'a'
    kps = progress2.modules[0].knowledge_points
    progress2.modules[0].knowledge_points = [kps[4], kps[0], kps[1], kps[2], kps[3]]
    assert is_frontier_locked(progress2, kps[4]) is True
    assert frontier_unlocked_nodes(progress2) == ["a"]
    assert next_objective(progress2, enforce_prerequisites=True).knowledge_point_id == "a"
    assert next_objective(progress2, enforce_prerequisites=False).knowledge_point_id == "e"


def test_fire_scheduler_implicit_credit_and_recheck_flag() -> None:
    progress = _linear_dag_progress()
    now = time.time()
    progress.mastery_levels["a"] = 0.95
    progress.mastery_levels["b"] = 0.95
    progress.repetition_states["a"] = RepetitionState(
        next_review_at=now + 86_400 * 5, stability=5.0, difficulty=0.3, retrievability=0.85
    )
    progress.repetition_states["b"] = RepetitionState(
        next_review_at=now + 86_400 * 5, stability=5.0, difficulty=0.3, retrievability=0.85
    )

    fire = FireRetentionScheduler()
    ev_pass = LearningEvidence(
        knowledge_point_id="c",
        timestamp=now,
        assessment_type="review",
        result="correct",
        quality=0.95,
    )
    out = fire.apply_evidence_with_fire(progress, "c", KnowledgeType.PROCEDURE, ev_pass, now=now)
    credited = {item["kp_id"]: item for item in out["propagation"]["credited"]}
    # Direct parent 'b' (depth 1, weight 0.5) gets larger boost than grandparent 'a' (depth 2, weight 0.25)
    assert credited["b"]["new_stability"] > credited["a"]["new_stability"] > 5.0

    ev_fail = LearningEvidence(
        knowledge_point_id="c",
        timestamp=now + 100,
        assessment_type="review",
        result="incorrect",
        quality=0.0,
    )
    fail_out = fire.apply_evidence_with_fire(
        progress, "c", KnowledgeType.PROCEDURE, ev_fail, now=now + 100
    )
    flagged_ids = {item["kp_id"] for item in fail_out["propagation"]["flagged_for_recheck"]}
    assert {"a", "b"} <= flagged_ids
    assert progress.stage_failure_notes["b"] == "recheck:fire_from:c"

    # Pluggable scheduler factory hook in scheduler.py
    set_active_scheduler_class(FireRetentionScheduler)
    try:
        assert isinstance(create_retention_scheduler(), FireRetentionScheduler)
    finally:
        set_active_scheduler_class(None)
    assert type(create_retention_scheduler()) is SpacedRepetitionScheduler


def test_interleaver_and_error_remediation_drill() -> None:
    progress = _linear_dag_progress()
    now = time.time()
    progress.mastery_levels["a"] = 0.95
    progress.mastery_levels["b"] = 0.95
    progress.repetition_states["a"] = RepetitionState(
        next_review_at=now - 86_400 * 3, stability=2.0, difficulty=0.3, retrievability=0.4
    )
    progress.repetition_states["b"] = RepetitionState(
        next_review_at=now - 86_400, stability=3.0, difficulty=0.3, retrievability=0.7
    )
    progress.error_records.append(
        ErrorRecord(
            id="e1",
            question_id="q1",
            knowledge_point_id="b",
            module_id="m1",
            error_type=ErrorType.UNDERSTANDING_DEVIATION,
            ai_confirmation="Inverted sign convention",
        )
    )

    batch = build_interleaved_batch(progress, last_kp_id="b", decaying_count=2, now=now)
    assert batch[0]["role"] == "frontier"
    assert batch[0]["knowledge_point_id"] == "c"
    assert len(batch) == 3
    assert batch[1]["knowledge_point_id"] != "b" or batch[1]["role"] == "remediation"

    drill = build_error_remediation_drill(progress.error_records[0], kp_name="Kirchhoff Loop")
    assert drill["drill_type"] == "contrastive_example"
    assert "remediation::deviation" in drill["anki_card"]["tags"]


def test_stem_verifier_math_safe_no_eval() -> None:
    ok = verify_math_answer("2 + 3 * 4", "14")
    assert ok.verified is True
    assert ok.allow_verified_mastery is True

    bad = verify_math_answer("2 + 2", "5")
    assert bad.verified is False
    assert bad.allow_verified_mastery is False

    # Must refuse arbitrary code injection cleanly
    inj = verify_math_answer("__import__('os').system('echo pwned')", "0")
    assert inj.verified is False
    assert inj.allow_verified_mastery is False


def test_get_effective_policy_preset_override(tmp_path: Path) -> None:
    cfg = tmp_path / "enf.json"
    pol = get_effective_enforcement_policy(settings_path=cfg)
    assert pol["effective"]["frontier_prerequisite_lock"] is True
    assert pol["effective"]["attempt_first_ui_lock"] is True
    assert pol["effective"]["sandbox_stem_verification"] is True
