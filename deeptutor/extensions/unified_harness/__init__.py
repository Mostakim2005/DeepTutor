"""Zone 4 Unified Learning Harness bridging LearnHarness (Zone 3b) into canonical LearningProgress."""

from __future__ import annotations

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

__all__ = [
    "DEFAULT_COMPACTION_CONTEXT_WINDOW",
    "DEFAULT_ENFORCEMENT_LEVEL",
    "DEFAULT_KEEP_RECENT_TOKENS",
    "DagCoverageCheckTool",
    "DagPlanInitTool",
    "DagProbeDoneTool",
    "DagProbeStepTool",
    "ENFORCEMENT_PRESETS",
    "FireRetentionScheduler",
    "KstDiagnosticSession",
    "LearnerModelStore",
    "StemVerificationResult",
    "UNIFIED_HARNESS_TOOL_NAMES",
    "apply_mermaid_plan_to_progress",
    "build_error_remediation_drill",
    "build_interleaved_batch",
    "build_learner_model_snapshot",
    "create_learner_model_router",
    "create_learning_enforcement_router",
    "frontier_unlocked_nodes",
    "get_effective_enforcement_policy",
    "is_frontier_lock_enabled",
    "is_frontier_locked",
    "load_enforcement_settings",
    "load_unified_dag_view",
    "maybe_compact_messages",
    "mount_learner_model_routes",
    "mount_learning_enforcement_routes",
    "progress_to_dag_view",
    "save_enforcement_settings",
    "verify_code_answer",
    "verify_math_answer",
]
