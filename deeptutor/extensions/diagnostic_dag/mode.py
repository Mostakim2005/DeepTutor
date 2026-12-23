"""LearnHarness Measure -> Plan -> Teach -> Practice mode bridged into MasteryLoopCapability."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from deeptutor.capabilities.protocol import PromptBlock
from deeptutor.core.context import UnifiedContext
from deeptutor.extensions._upstream.learnharness import (
    CoverageEntry,
    CoverageSummary,
    batch_runs,
    coverage_of,
    effective_compaction_threshold,
    estimate_context_tokens,
    parse_mermaid_plan,
    select_compaction_cut,
)
from deeptutor.extensions.diagnostic_dag.store import (
    DiagnosticDagState,
    DiagnosticDagStore,
    DiagnosticStage,
    NodeMasteryLabel,
)
from deeptutor.extensions.pentagram.anki_proxy import export_practice_engine_bank
from deeptutor.extensions.pentagram.fsrs_scheduler import Rating, schedule_fsrs

_PROMPTS_ROOT = Path(__file__).resolve().parents[1] / "_upstream" / "learnharness" / "prompts"

_STAGE_PROMPT_FILES: dict[DiagnosticStage, tuple[str, ...]] = {
    "measure": ("prober/10-probe-doctrine.md",),
    "plan": ("teacher/05-method.md", "teacher/10-planning.md"),
    "teach": ("teacher/05-method.md", "teacher/20-teaching.md"),
    "practice": ("practice/10-doctrine.md",),
}

_ALLOWED_TRANSITIONS: dict[DiagnosticStage, frozenset[DiagnosticStage]] = {
    "measure": frozenset({"measure", "plan"}),
    "plan": frozenset({"plan", "teach", "measure"}),
    "teach": frozenset({"teach", "practice", "plan"}),
    "practice": frozenset({"practice", "teach", "plan"}),
}


def load_stage_prompt(stage: DiagnosticStage) -> str:
    """Load verbatim LearnHarness stage prompt markdown from Zone 3b."""
    rel_paths = _STAGE_PROMPT_FILES.get(stage)
    if not rel_paths:
        raise ValueError(f"Unknown diagnostic DAG stage: {stage!r}")
    parts: list[str] = []
    for rel in rel_paths:
        path = _PROMPTS_ROOT / rel
        if not path.is_file():
            raise FileNotFoundError(f"Missing Zone 3b LearnHarness prompt: {path}")
        parts.append(path.read_text(encoding="utf-8").strip())
    return "\n\n---\n\n".join(part for part in parts if part)


def is_diagnostic_dag_context(context: UnifiedContext) -> bool:
    """Return True when the turn activates LearnHarness Diagnostic DAG mode."""
    meta = context.metadata or {}
    return bool(
        meta.get("diagnostic_dag_mode")
        or str(meta.get("mastery_session_mode") or "").strip().lower() == "diagnostic_dag"
    )


def _workspace_id_for_context(context: UnifiedContext) -> str:
    meta = context.metadata or {}
    explicit = str(
        meta.get("diagnostic_dag_workspace_id") or meta.get("workspace_id") or ""
    ).strip()
    if explicit:
        return explicit
    ws = getattr(context.runtime, "workspace", None)
    ws_id = str(getattr(ws, "workspace_id", "") or "").strip()
    return ws_id or "default"


class DiagnosticDagEngine:
    """State-machine orchestrator enforcing Measure -> Plan -> Teach -> Practice."""

    def __init__(self, store: DiagnosticDagStore | None = None) -> None:
        self.store = store or DiagnosticDagStore()

    def transition_stage(
        self,
        workspace_id: str,
        target_stage: DiagnosticStage,
        *,
        mermaid_plan: str | None = None,
    ) -> DiagnosticDagState:
        state = self.store.load(workspace_id)
        allowed = _ALLOWED_TRANSITIONS.get(state.stage, frozenset())
        if target_stage not in allowed:
            raise ValueError(
                f"Illegal diagnostic DAG stage transition: {state.stage} -> {target_stage}"
            )

        if target_stage == "plan":
            if mermaid_plan is not None:
                tree = parse_mermaid_plan(
                    mermaid_plan,
                    version=state.plan.version + 1 if state.plan.nodes else 1,
                )
                state.plan = tree
                for node in tree.nodes:
                    state.node_states.setdefault(node.id, "unmeasured")
            elif not state.plan.nodes:
                raise ValueError("Entering 'plan' stage requires a valid Mermaid 'graph TD' DAG.")

        if target_stage in {"teach", "practice"} and not state.plan.nodes:
            raise ValueError(
                f"Cannot enter '{target_stage}' stage before a prerequisite DAG is planned."
            )

        state.stage = target_stage
        self.store.save(state)
        return state

    def record_quiz_step(
        self,
        workspace_id: str,
        *,
        node_id: str,
        outcome: NodeMasteryLabel | None = None,
        question_type: str = "check",
    ) -> DiagnosticDagState:
        state = self.store.load(workspace_id)
        valid_ids = {n.id for n in state.plan.nodes}
        if node_id not in valid_ids:
            raise ValueError(f"Unknown plan node id: {node_id!r}")
        state.quiz_events.append({"nodeId": node_id, "type": question_type})
        if outcome is not None:
            state.node_states[node_id] = outcome
        elif state.node_states.get(node_id, "unmeasured") == "unmeasured":
            state.node_states[node_id] = "in_progress"
        self.store.save(state)
        return state

    def schedule_practice_review(
        self,
        workspace_id: str,
        *,
        node_id: str,
        rating: Rating,
        now: float,
        cards: list[dict[str, Any]] | None = None,
        deck_name: str = "DeepTutor::DiagnosticDAG",
    ) -> dict[str, Any]:
        state = self.store.load(workspace_id)
        valid_ids = {n.id for n in state.plan.nodes}
        if node_id not in valid_ids:
            raise ValueError(f"Unknown plan node id: {node_id!r}")

        prev_fsrs = state.fsrs_states.get(node_id, {})
        next_fsrs = schedule_fsrs(prev_fsrs, rating, now)
        state.fsrs_states[node_id] = next_fsrs
        state.node_states[node_id] = (
            "gap"
            if rating == "again"
            else ("verified" if rating in {"good", "easy"} else "in_progress")
        )
        if state.stage == "teach":
            state.stage = "practice"
        self.store.save(state)

        practice_bank = (
            export_practice_engine_bank(
                cards,
                deck_name=deck_name,
                source_kind="diagnostic_dag",
                source_id=f"{workspace_id}:{node_id}",
            )
            if cards
            else None
        )
        return {
            "workspace_id": workspace_id,
            "node_id": node_id,
            "mastery": state.node_states[node_id],
            "fsrs": next_fsrs,
            "practice_bank": practice_bank,
        }

    def check_coverage(
        self,
        workspace_id: str,
        messages: Sequence[dict[str, Any]],
        chat_id: str,
        *,
        token_budget: int = 2_000,
    ) -> dict[str, Any]:
        state = self.store.load(workspace_id)
        summary: CoverageSummary = coverage_of(messages, state.coverage_entries, chat_id)
        runs = batch_runs(summary.slots, summary.uncovered, budget=token_budget)
        return {
            "covered_count": summary.covered_count,
            "uncovered_count": summary.uncovered_count,
            "covered_tokens": summary.covered_tokens,
            "uncovered_tokens": summary.uncovered_tokens,
            "batch_count": len(runs),
            "batches": [[slot.message_id for slot in batch] for batch in runs],
        }

    def mark_covered(
        self,
        workspace_id: str,
        chat_id: str,
        fingerprints: Sequence[str],
    ) -> int:
        state = self.store.load(workspace_id)
        existing = {(e.chat_id, e.fp) for e in state.coverage_entries}
        added = 0
        for fp in fingerprints:
            if (chat_id, fp) not in existing:
                state.coverage_entries.append(CoverageEntry(chat_id=chat_id, fp=fp))
                existing.add((chat_id, fp))
                added += 1
        if added:
            self.store.save(state)
        return added

    def evaluate_compaction(
        self,
        messages: Sequence[dict[str, Any]],
        *,
        context_window: int = 128_000,
        keep_recent_tokens: int = 20_000,
    ) -> dict[str, Any]:
        tokens = estimate_context_tokens(messages)
        threshold = effective_compaction_threshold(context_window)
        needs_compaction = tokens >= threshold
        cut = (
            select_compaction_cut(messages, keep_recent_tokens=keep_recent_tokens)
            if needs_compaction
            else 0
        )
        return {
            "estimated_tokens": tokens,
            "threshold": threshold,
            "needs_compaction": needs_compaction,
            "cut_index": cut,
        }


def build_diagnostic_dag_prompt_block(
    context: UnifiedContext,
    *,
    store: DiagnosticDagStore | None = None,
) -> PromptBlock:
    """Build the Zone 3b stage prompt + current DAG view for ``MasteryLoopCapability``."""
    active_store = store or DiagnosticDagStore()
    ws_id = _workspace_id_for_context(context)
    state = active_store.load(ws_id)
    meta = context.metadata or {}
    explicit_stage = str(meta.get("diagnostic_dag_stage") or "").strip().lower()
    stage: DiagnosticStage = (
        explicit_stage  # type: ignore[assignment]
        if explicit_stage in {"measure", "plan", "teach", "practice"}
        else state.stage
    )
    doctrine = load_stage_prompt(stage)
    view = state.derived_view()
    summary_header = (
        f"[Diagnostic DAG Mode | workspace={ws_id} | stage={stage} | "
        f"current_node={view['current_node_id'] or 'none'} | nodes={len(view['nodes'])}]"
    )
    return PromptBlock("diagnostic_dag_mode", f"{summary_header}\n\n{doctrine}")
