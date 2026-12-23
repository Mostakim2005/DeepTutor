"""Real ``BaseTool`` implementations for LearnHarness diagnostic probe, plan init, and coverage."""

from __future__ import annotations

import json
import time
from typing import Any

from deeptutor.core.tool_protocol import BaseTool, ToolDefinition, ToolParameter, ToolResult
from deeptutor.extensions._upstream.learnharness import (
    CoverageEntry,
    batch_runs,
    coverage_of,
)
from deeptutor.extensions.unified_harness.projection import (
    apply_mermaid_plan_to_progress,
    progress_to_dag_view,
)

PROBE = "probe"
OUTLINE = "outline"

UNIFIED_HARNESS_TOOL_NAMES: tuple[str, ...] = (
    "dag_probe_step",
    "dag_probe_done",
    "dag_plan_init",
    "dag_coverage_check",
)


def _load_store() -> Any:
    from deeptutor.learning.storage import LearningStore

    return LearningStore()


def _resolve_path_id(kwargs: dict[str, Any]) -> str:
    return str(kwargs.get("_mastery_path_id") or kwargs.get("path_id") or "").strip()


def _check_mode(tool_name: str, kwargs: dict[str, Any]) -> ToolResult | None:
    from deeptutor.capabilities.mastery.mode import tool_is_allowed, wrong_mode_message

    mode = kwargs.get("_mastery_session_mode")
    if not tool_is_allowed(tool_name, mode):
        return ToolResult(success=False, content=wrong_mode_message(tool_name, mode))
    return None


class DagProbeStepTool(BaseTool):
    """Record one diagnostic probe result directly against canonical ``LearningProgress``."""

    @property
    def name(self) -> str:
        return "dag_probe_step"

    def get_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name=self.name,
            description=(
                "Record a learner probe response for one knowledge point in canonical "
                "LearningProgress and return the next diagnostic target."
            ),
            parameters=[
                ToolParameter(
                    name="knowledge_point_id", type="string", description="Target objective ID."
                ),
                ToolParameter(
                    name="result",
                    type="string",
                    description="Probe outcome.",
                    enum=["correct", "partial", "incorrect"],
                ),
                ToolParameter(
                    name="feedback",
                    type="string",
                    description="Brief diagnostic note.",
                    required=False,
                    default="",
                ),
            ],
        )

    async def execute(self, **kwargs: Any) -> ToolResult:
        refusal = _check_mode(self.name, kwargs)
        if refusal is not None:
            return refusal

        path_id = _resolve_path_id(kwargs)
        kp_id = str(kwargs.get("knowledge_point_id") or "").strip()
        result = str(kwargs.get("result") or "").strip().lower()
        feedback = str(kwargs.get("feedback") or "").strip()
        if not path_id or not kp_id or result not in {"correct", "partial", "incorrect"}:
            return ToolResult(
                success=False,
                content="dag_probe_step requires path_id, knowledge_point_id, and result (correct|partial|incorrect).",
            )

        from deeptutor.learning.models import LearningEvidence

        store = _load_store()
        now = time.time()
        with store.transaction(path_id, create=True) as tx:
            progress = tx.progress
            quality = 0.9 if result == "correct" else (0.5 if result == "partial" else 0.1)
            progress.learning_evidence.append(
                LearningEvidence(
                    evidence_id=f"probe:{kp_id}:{int(now * 1000)}",
                    knowledge_point_id=kp_id,
                    timestamp=now,
                    source="dag_probe",
                    assessment_type="qualitative",
                    result=result,  # type: ignore[arg-type]
                    quality=quality,
                    feedback=feedback[:400],
                    session_id=str(kwargs.get("_session_id") or ""),
                    turn_id=str(kwargs.get("_turn_id") or ""),
                )
            )
            progress.mastery_levels[kp_id] = quality
            if result == "incorrect":
                progress.stage_failure_notes[kp_id] = f"gap:probe:{feedback[:120]}"
            elif result == "correct":
                progress.stage_failure_notes.pop(kp_id, None)
                if kp_id in progress.knowledge_types:
                    from deeptutor.learning.models import KnowledgeType

                    if progress.knowledge_types[kp_id] in {
                        KnowledgeType.CONCEPT,
                        KnowledgeType.DESIGN,
                    }:
                        progress.qualitative_mastery[kp_id] = True
            tx.emit(
                "unified_harness.probe_step",
                {"kp_id": kp_id, "result": result, "quality": quality},
            )
            # Compute next diagnostic candidate if KST helper is available
            next_probe_kp: str | None = None
            inferred_mastered: list[str] = []
            try:
                from deeptutor.extensions.unified_harness.diagnostic import KstDiagnosticSession

                diag = KstDiagnosticSession.from_progress(progress)
                update = diag.record_outcome(kp_id, result == "correct")
                inferred_mastered = update.get("inferred_mastered", [])
                for anc_id in inferred_mastered:
                    progress.mastery_levels.setdefault(anc_id, 0.85)
                next_probe_kp = diag.next_probe_node()
            except Exception:
                pass
            view = progress_to_dag_view(progress, stage="measure", workspace_id=path_id)

        payload = {
            "path_id": path_id,
            "knowledge_point_id": kp_id,
            "result": result,
            "inferred_mastered": inferred_mastered,
            "next_probe_kp": next_probe_kp,
            "dag_current_node_id": view["current_node_id"],
        }
        return ToolResult(success=True, content=json.dumps(payload, ensure_ascii=False))


class DagProbeDoneTool(BaseTool):
    """Complete diagnostic probing on canonical ``LearningProgress`` and transition to ``outline``."""

    @property
    def name(self) -> str:
        return "dag_probe_done"

    def get_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name=self.name,
            description=(
                "Finish the diagnostic probe phase, record the floor/ceiling summary in "
                "canonical LearningProgress, and switch the session to outline mode."
            ),
            parameters=[
                ToolParameter(
                    name="summary",
                    type="string",
                    description="Concise summary of verified priors and gaps discovered during probing.",
                    required=False,
                    default="",
                ),
            ],
        )

    async def execute(self, **kwargs: Any) -> ToolResult:
        refusal = _check_mode(self.name, kwargs)
        if refusal is not None:
            return refusal

        path_id = _resolve_path_id(kwargs)
        summary = str(kwargs.get("summary") or "").strip()
        if not path_id:
            return ToolResult(success=False, content="dag_probe_done requires an active path_id.")

        from deeptutor.learning.models import LearnerProfile, LearningStage

        store = _load_store()
        with store.transaction(path_id, create=True) as tx:
            progress = tx.progress
            progress.current_stage = LearningStage.EXPLAIN
            if progress.learner_profile is None:
                progress.learner_profile = LearnerProfile()
            if summary:
                existing_notes = progress.learner_profile.notes.strip()
                tag = f"[probe_done] {summary}"
                progress.learner_profile.notes = (
                    f"{existing_notes}\n{tag}".strip() if existing_notes else tag
                )
            tx.emit("unified_harness.probe_done", {"summary": summary[:300]})
            verified = sorted(
                kp_id for kp_id, score in progress.mastery_levels.items() if float(score) >= 0.85
            )
            gaps = sorted(
                kp_id
                for kp_id, note in progress.stage_failure_notes.items()
                if str(note).startswith("gap:")
            )

        bind_mode = kwargs.get("_bind_active_mode")
        if callable(bind_mode):
            bind_mode(OUTLINE)

        payload = {
            "path_id": path_id,
            "mode": OUTLINE,
            "stage": "plan",
            "verified_priors": verified,
            "gaps": gaps,
            "summary": summary,
        }
        return ToolResult(success=True, content=json.dumps(payload, ensure_ascii=False))


class DagPlanInitTool(BaseTool):
    """Sync a Mermaid ``graph TD`` prerequisite DAG directly into ``LearningProgress``."""

    @property
    def name(self) -> str:
        return "dag_plan_init"

    def get_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name=self.name,
            description=(
                "Parse a Mermaid graph TD prerequisite DAG, validate acyclicity, and write "
                "modules + KnowledgePoint.prerequisite_ids directly into LearningProgress."
            ),
            parameters=[
                ToolParameter(
                    name="mermaid",
                    type="string",
                    description="Mermaid graph TD diagram defining prerequisite edges.",
                ),
            ],
        )

    async def execute(self, **kwargs: Any) -> ToolResult:
        refusal = _check_mode(self.name, kwargs)
        if refusal is not None:
            return refusal

        path_id = _resolve_path_id(kwargs)
        mermaid = str(kwargs.get("mermaid") or "").strip()
        if not path_id or not mermaid:
            return ToolResult(
                success=False, content="dag_plan_init requires path_id and non-empty mermaid."
            )

        store = _load_store()
        try:
            with store.transaction(path_id, create=True) as tx:
                _progress, tree = apply_mermaid_plan_to_progress(tx.progress, mermaid)
                tx.emit(
                    "unified_harness.plan_initialized",
                    {"node_count": len(tree.nodes), "edge_count": len(tree.edges)},
                )
                view = progress_to_dag_view(tx.progress, stage="plan", workspace_id=path_id)
        except ValueError as exc:
            return ToolResult(success=False, content=f"Invalid prerequisite DAG: {exc}")

        return ToolResult(success=True, content=json.dumps(view, ensure_ascii=False))


class DagCoverageCheckTool(BaseTool):
    """Check which assistant messages in the current chat have been verified/covered."""

    @property
    def name(self) -> str:
        return "dag_coverage_check"

    def get_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name=self.name,
            description=(
                "Inspect conversation coverage using LearnHarness fingerprint tracking and "
                "return uncovered token batches."
            ),
            parameters=[
                ToolParameter(
                    name="messages",
                    type="array",
                    description="Conversation messages with role and content.",
                    items={"type": "object"},
                ),
                ToolParameter(
                    name="covered_fingerprints",
                    type="array",
                    description="Already covered message fingerprints.",
                    required=False,
                    default=[],
                    items={"type": "string"},
                ),
                ToolParameter(
                    name="token_budget",
                    type="integer",
                    description="Max tokens per coverage review batch.",
                    required=False,
                    default=2000,
                ),
            ],
        )

    async def execute(self, **kwargs: Any) -> ToolResult:
        messages = kwargs.get("messages") or []
        chat_id = str(kwargs.get("_session_id") or kwargs.get("chat_id") or "default")
        covered = [
            CoverageEntry(chat_id=chat_id, fp=str(fp))
            for fp in (kwargs.get("covered_fingerprints") or [])
            if str(fp).strip()
        ]
        budget = max(100, int(kwargs.get("token_budget") or 2000))
        summary = coverage_of(messages, covered, chat_id)
        runs = batch_runs(summary.slots, summary.uncovered, budget=budget)
        payload = {
            "covered_count": summary.covered_count,
            "uncovered_count": summary.uncovered_count,
            "covered_tokens": summary.covered_tokens,
            "uncovered_tokens": summary.uncovered_tokens,
            "batch_count": len(runs),
            "batches": [[slot.message_id for slot in batch] for batch in runs],
        }
        return ToolResult(success=True, content=json.dumps(payload, ensure_ascii=False))


UNIFIED_HARNESS_TOOL_TYPES: tuple[type[BaseTool], ...] = (
    DagProbeStepTool,
    DagProbeDoneTool,
    DagPlanInitTool,
    DagCoverageCheckTool,
)

__all__ = [
    "DagCoverageCheckTool",
    "DagPlanInitTool",
    "DagProbeDoneTool",
    "DagProbeStepTool",
    "PROBE",
    "UNIFIED_HARNESS_TOOL_NAMES",
    "UNIFIED_HARNESS_TOOL_TYPES",
]
