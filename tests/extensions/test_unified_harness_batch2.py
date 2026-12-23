"""Batch 2 tests: Unified Runtime Harness tools, mode gating, projection, compaction, and legacy fallback."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from deeptutor.capabilities.mastery.loop import MasteryLoopCapability
from deeptutor.capabilities.mastery.mode import OUTLINE, PROBE, STUDY, tool_is_allowed
from deeptutor.core.context import UnifiedContext
from deeptutor.extensions.diagnostic_dag.router import create_diagnostic_dag_router
from deeptutor.extensions.diagnostic_dag.store import DiagnosticDagStore
from deeptutor.extensions.unified_harness.compaction_hook import maybe_compact_messages
from deeptutor.extensions.unified_harness.projection import (
    apply_mermaid_plan_to_progress,
    load_unified_dag_view,
    progress_to_dag_view,
)
from deeptutor.extensions.unified_harness.tools import (
    DagCoverageCheckTool,
    DagPlanInitTool,
    DagProbeDoneTool,
    DagProbeStepTool,
)
from deeptutor.learning.models import (
    KnowledgePoint,
    KnowledgeType,
    LearningModule,
    LearningProgress,
)
from deeptutor.learning.storage import LearningStore


def test_probe_mode_gating_and_e2e_tool_flow(tmp_path: Path, monkeypatch: Any) -> None:
    store = LearningStore(root=tmp_path / "learning")
    monkeypatch.setattr(
        "deeptutor.extensions.unified_harness.tools._load_store",
        lambda: store,
    )

    # Mode enforcement: probe tools only allowed in probe mode (or unrecorded legacy mode)
    assert tool_is_allowed("dag_probe_step", PROBE) is True
    assert tool_is_allowed("dag_probe_step", STUDY) is False
    assert tool_is_allowed("dag_probe_done", PROBE) is True
    assert tool_is_allowed("dag_probe_done", OUTLINE) is False
    assert tool_is_allowed("dag_plan_init", PROBE) is True
    assert tool_is_allowed("dag_plan_init", OUTLINE) is True
    assert tool_is_allowed("dag_plan_init", STUDY) is False
    assert tool_is_allowed("dag_probe_step", None) is True

    cap = MasteryLoopCapability()
    ctx = UnifiedContext(
        session_id="s-probe",
        user_message="Start calculus",
        metadata={
            "mastery_mode": True,
            "mastery_path_id": "calc-1",
            "mastery_session_mode": PROBE,
            "turn_id": "t-1",
        },
    )

    # 1. Initialize DAG plan directly in LearningProgress
    plan_kwargs = cap.augment_kwargs(
        "dag_plan_init",
        {
            "mermaid": 'graph TD\n    limits["Limits"] --> deriv["Derivatives"]\n    deriv --> chain["Chain Rule"]\n'
        },
        ctx,
    )
    plan_res = asyncio.run(DagPlanInitTool().execute(**plan_kwargs))
    assert plan_res.success is True
    plan_view = json.loads(plan_res.content)
    assert plan_view["source"] == "learning_progress"
    assert plan_view["topological_order"] == ["limits", "deriv", "chain"]

    # 2. Step probe outcomes against canonical LearningProgress
    step_kwargs = cap.augment_kwargs(
        "dag_probe_step",
        {"knowledge_point_id": "limits", "result": "correct", "feedback": "Solid intuition"},
        ctx,
    )
    step_res = asyncio.run(DagProbeStepTool().execute(**step_kwargs))
    assert step_res.success is True

    step2_kwargs = cap.augment_kwargs(
        "dag_probe_step",
        {
            "knowledge_point_id": "chain",
            "result": "incorrect",
            "feedback": "Missed inner derivative",
        },
        ctx,
    )
    step2_res = asyncio.run(DagProbeStepTool().execute(**step2_kwargs))
    assert step2_res.success is True

    # 3. Finish probing -> transitions turn mode to 'outline' and records summary
    done_kwargs = cap.augment_kwargs(
        "dag_probe_done",
        {"summary": "Limits solid; chain rule gap."},
        ctx,
    )
    done_res = asyncio.run(DagProbeDoneTool().execute(**done_kwargs))
    assert done_res.success is True
    done_data = json.loads(done_res.content)
    assert done_data["mode"] == OUTLINE
    assert ctx.metadata["mastery_session_mode"] == OUTLINE
    assert "limits" in done_data["verified_priors"]
    assert "chain" in done_data["gaps"]

    # Calling dag_probe_step after transitioning to outline must be refused
    refused = asyncio.run(
        DagProbeStepTool().execute(
            **cap.augment_kwargs(
                "dag_probe_step",
                {"knowledge_point_id": "deriv", "result": "correct"},
                ctx,
            )
        )
    )
    assert refused.success is False
    assert "mastery_mode" in refused.content

    # Coverage check works in any mode
    cov_res = asyncio.run(
        DagCoverageCheckTool().execute(
            messages=[
                {"id": "m1", "role": "user", "content": "Explain limits"},
                {"id": "m2", "role": "assistant", "content": "Limits describe approaching values."},
            ]
        )
    )
    assert cov_res.success is True
    assert json.loads(cov_res.content)["uncovered_count"] == 1

    # Verify canonical LearningProgress was updated directly
    loaded = store.load("calc-1")
    assert loaded is not None
    assert loaded.mastery_levels["limits"] == 0.9
    assert loaded.stage_failure_notes["chain"].startswith("gap:probe:")
    assert loaded.learner_profile is not None
    assert "[probe_done]" in loaded.learner_profile.notes


def test_projection_preserves_existing_progress_and_legacy_fallback(tmp_path: Path) -> None:
    learn_store = LearningStore(root=tmp_path / "learning")
    legacy_store = DiagnosticDagStore(base_dir=tmp_path / "legacy")

    # Legacy fallback when LearningProgress is empty
    legacy_store.set_plan_from_mermaid("ws-leg", 'graph TD\n    a["Alpha"] --> b["Beta"]\n')
    legacy_view = load_unified_dag_view(
        "ws-leg", learning_store=learn_store, legacy_store=legacy_store
    )
    assert legacy_view["source"] == "legacy_fallback"
    assert legacy_view["topological_order"] == ["a", "b"]

    # Canonical LearningProgress sync preserves existing mastery metadata
    progress = LearningProgress(
        book_id="ws-canon",
        modules=[
            LearningModule(
                id="m1",
                name="Foundations",
                order=0,
                knowledge_points=[
                    KnowledgePoint(
                        id="a",
                        name="Old Alpha",
                        type=KnowledgeType.PROCEDURE,
                        module_id="m1",
                    )
                ],
            )
        ],
        mastery_levels={"a": 0.95},
    )
    updated, _tree = apply_mermaid_plan_to_progress(
        progress, 'graph TD\n    a["Alpha"] --> b["Beta"]\n'
    )
    assert updated.mastery_levels["a"] == 0.95
    assert updated.modules[0].knowledge_points[0].type == KnowledgeType.PROCEDURE
    view = progress_to_dag_view(updated, workspace_id="ws-canon")
    assert view["source"] == "learning_progress"
    assert next(n for n in view["nodes"] if n["id"] == "a")["mastery"] == "verified"


def test_compaction_hook_preserves_prefix_and_state_snapshots() -> None:
    messages = [
        {"role": "system", "content": "Foundation system prompt (must stay untouched)."},
        {
            "role": "system",
            "content": "[Runtime context: mastery_session_mode]\nCurrent mode: `probe`.",
        },
        {"role": "user", "content": "u1 " + ("x" * 4000)},
        {"role": "system", "content": "[Diagnostic DAG Mode | stage=measure]"},
        {"role": "assistant", "content": "a1 " + ("y" * 4000)},
        {"role": "user", "content": "u2 " + ("z" * 4000)},
        {"role": "assistant", "content": "a2 recent"},
    ]
    res = maybe_compact_messages(messages, context_window=18_000, keep_recent_tokens=600)
    assert res["compacted"] is True
    assert res["dropped_count"] >= 1
    assert messages[0]["content"].startswith("Foundation system prompt")
    assert any("[Diagnostic DAG Mode" in str(m.get("content", "")) for m in messages)
    assert any(m.get("customType") == "compaction" for m in messages)
    assert messages[-1]["content"] == "a2 recent"


def test_diagnostic_dag_router_uses_canonical_store(tmp_path: Path) -> None:
    import pytest

    fastapi = pytest.importorskip("fastapi")
    testclient = pytest.importorskip("fastapi.testclient")

    ls = LearningStore(root=tmp_path / "learning")
    legacy = DiagnosticDagStore(base_dir=tmp_path / "legacy")
    app = fastapi.FastAPI()
    app.include_router(create_diagnostic_dag_router(store=legacy, learning_store=ls))
    client = testclient.TestClient(app)

    put_res = client.put(
        "/api/pentagram/diagnostic-dag/ws-api/plan",
        json={"mermaid": 'graph TD\n    v["Vectors"] --> m["Matrices"]\n', "stage": "plan"},
    )
    assert put_res.status_code == 200
    assert put_res.json()["source"] == "learning_progress"
    assert ls.load("ws-api") is not None

    quiz_res = client.post(
        "/api/pentagram/diagnostic-dag/ws-api/quiz-step",
        json={"node_id": "v", "outcome": "verified"},
    )
    assert quiz_res.status_code == 200
    assert ls.load("ws-api").mastery_levels["v"] == 0.95
