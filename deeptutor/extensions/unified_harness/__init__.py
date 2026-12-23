"""Zone 4 Unified Learning Harness bridging LearnHarness (Zone 3b) into canonical LearningProgress."""

from __future__ import annotations

from importlib import import_module
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from deeptutor.extensions.unified_harness.compaction_hook import (
        DEFAULT_COMPACTION_CONTEXT_WINDOW,
        DEFAULT_KEEP_RECENT_TOKENS,
        maybe_compact_messages,
    )
    from deeptutor.extensions.unified_harness.diagnostic import (
        KstDiagnosticSession,
        frontier_unlocked_nodes,
        is_frontier_locked,
    )
    from deeptutor.extensions.unified_harness.enforcement import (
        DEFAULT_ENFORCEMENT_LEVEL,
        ENFORCEMENT_PRESETS,
        create_learning_enforcement_router,
        get_effective_enforcement_policy,
        is_frontier_lock_enabled,
        load_enforcement_settings,
        mount_learning_enforcement_routes,
        save_enforcement_settings,
    )
    from deeptutor.extensions.unified_harness.fire_scheduler import FireRetentionScheduler
    from deeptutor.extensions.unified_harness.interleaver import (
        build_error_remediation_drill,
        build_interleaved_batch,
    )
    from deeptutor.extensions.unified_harness.learner_model import (
        LearnerModelStore,
        build_learner_model_snapshot,
        create_learner_model_router,
        mount_learner_model_routes,
    )
    from deeptutor.extensions.unified_harness.projection import (
        apply_mermaid_plan_to_progress,
        load_unified_dag_view,
        progress_to_dag_view,
    )
    from deeptutor.extensions.unified_harness.stem_verifier import (
        StemVerificationResult,
        verify_code_answer,
        verify_math_answer,
    )
    from deeptutor.extensions.unified_harness.tools import (
        UNIFIED_HARNESS_TOOL_NAMES,
        DagCoverageCheckTool,
        DagPlanInitTool,
        DagProbeDoneTool,
        DagProbeStepTool,
    )

_EXPORTS: dict[str, str] = {
    "DEFAULT_COMPACTION_CONTEXT_WINDOW": "compaction_hook",
    "DEFAULT_KEEP_RECENT_TOKENS": "compaction_hook",
    "maybe_compact_messages": "compaction_hook",
    "KstDiagnosticSession": "diagnostic",
    "frontier_unlocked_nodes": "diagnostic",
    "is_frontier_locked": "diagnostic",
    "DEFAULT_ENFORCEMENT_LEVEL": "enforcement",
    "ENFORCEMENT_PRESETS": "enforcement",
    "create_learning_enforcement_router": "enforcement",
    "get_effective_enforcement_policy": "enforcement",
    "is_frontier_lock_enabled": "enforcement",
    "load_enforcement_settings": "enforcement",
    "mount_learning_enforcement_routes": "enforcement",
    "save_enforcement_settings": "enforcement",
    "FireRetentionScheduler": "fire_scheduler",
    "build_error_remediation_drill": "interleaver",
    "build_interleaved_batch": "interleaver",
    "LearnerModelStore": "learner_model",
    "build_learner_model_snapshot": "learner_model",
    "create_learner_model_router": "learner_model",
    "mount_learner_model_routes": "learner_model",
    "apply_mermaid_plan_to_progress": "projection",
    "load_unified_dag_view": "projection",
    "progress_to_dag_view": "projection",
    "StemVerificationResult": "stem_verifier",
    "verify_code_answer": "stem_verifier",
    "verify_math_answer": "stem_verifier",
    "UNIFIED_HARNESS_TOOL_NAMES": "tools",
    "DagCoverageCheckTool": "tools",
    "DagPlanInitTool": "tools",
    "DagProbeDoneTool": "tools",
    "DagProbeStepTool": "tools",
}

__all__ = sorted(_EXPORTS)


def __getattr__(name: str) -> Any:
    submodule = _EXPORTS.get(name)
    if submodule is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(import_module(f"{__name__}.{submodule}"), name)
    globals()[name] = value
    return value
