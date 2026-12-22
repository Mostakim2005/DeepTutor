"""Zone 3b: Minimal Python port of LearnHarness pure core algorithms.

See ``UPSTREAM_PROVENANCE.json`` for source repo, commit SHA, and license.
Do NOT add DeepTutor-specific glue here; place adapters in Zone 4
(``deeptutor/extensions/diagnostic_dag/``).
"""

from .compaction import (
    COMPACTION_RESERVE_TOKENS,
    DEFAULT_COMPACTION_THRESHOLD_TOKENS,
    KEEP_RECENT_TOKENS,
    calculate_context_tokens,
    effective_compaction_threshold,
    estimate_context_tokens,
    estimate_message_tokens,
    is_failed_assistant,
    last_assistant_usage_index,
    select_compaction_cut,
)
from .coverage import (
    CoverageEntry,
    CoverageSlot,
    CoverageSummary,
    batch_runs,
    coverage_of,
    coverage_slots,
    covered_set,
    message_fingerprint,
    message_view_lines,
    view_tokens,
)
from .plan import (
    DerivedPlanStatuses,
    PlanEdge,
    PlanNode,
    PlanNodeStatus,
    PlanTree,
    derive_plan_statuses,
    derived_node_status,
    parse_mermaid_plan,
    topological_order,
    validate_plan_tree,
)

__all__ = [
    "COMPACTION_RESERVE_TOKENS",
    "DEFAULT_COMPACTION_THRESHOLD_TOKENS",
    "KEEP_RECENT_TOKENS",
    "CoverageEntry",
    "CoverageSlot",
    "CoverageSummary",
    "DerivedPlanStatuses",
    "PlanEdge",
    "PlanNode",
    "PlanNodeStatus",
    "PlanTree",
    "batch_runs",
    "calculate_context_tokens",
    "coverage_of",
    "coverage_slots",
    "covered_set",
    "derive_plan_statuses",
    "derived_node_status",
    "effective_compaction_threshold",
    "estimate_context_tokens",
    "estimate_message_tokens",
    "is_failed_assistant",
    "last_assistant_usage_index",
    "message_fingerprint",
    "message_view_lines",
    "parse_mermaid_plan",
    "select_compaction_cut",
    "topological_order",
    "validate_plan_tree",
    "view_tokens",
]
