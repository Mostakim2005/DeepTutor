"""FastAPI router for Unified Diagnostic DAG views backed by canonical ``LearningProgress``."""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, Field

from deeptutor.extensions.diagnostic_dag.mode import DiagnosticDagEngine
from deeptutor.extensions.diagnostic_dag.store import (
    DiagnosticDagStore,
    DiagnosticStage,
    NodeMasteryLabel,
)
from deeptutor.extensions.pentagram.anki_proxy import AnkiConnectClient
from deeptutor.extensions.pentagram.fsrs_scheduler import Rating
from deeptutor.extensions.transformations.export_bridge import (
    export_insight_to_obsidian_and_rag,
)
from deeptutor.extensions.unified_harness.projection import (
    apply_mermaid_plan_to_progress,
    load_unified_dag_view,
    progress_to_dag_view,
)

if TYPE_CHECKING:
    from fastapi import APIRouter, FastAPI

logger = logging.getLogger(__name__)

_STAGE_TO_LEARNING_STAGE = {
    "measure": "diagnostic",
    "plan": "explain",
    "teach": "explain",
    "practice": "practice",
}


class PlanMermaidUpdateRequest(BaseModel):
    mermaid: str = Field(min_length=1, max_length=100_000)
    stage: DiagnosticStage | None = None


class StageTransitionRequest(BaseModel):
    stage: DiagnosticStage
    mermaid: str | None = None


class QuizStepRequest(BaseModel):
    node_id: str = Field(min_length=1, max_length=120)
    outcome: NodeMasteryLabel | None = None
    question_type: str = Field(default="check", max_length=32)


class PracticeReviewRequest(BaseModel):
    node_id: str = Field(min_length=1, max_length=120)
    rating: Rating
    now: float | None = None
    cards: list[dict[str, Any]] = Field(default_factory=list)
    push_anki: bool = False
    deck_name: str = Field(default="DeepTutor::DiagnosticDAG", max_length=120)


def create_diagnostic_dag_router(
    store: DiagnosticDagStore | None = None,
    *,
    learning_store: Any = None,
) -> APIRouter:
    """Create the ``/api/pentagram/diagnostic-dag`` router over canonical ``LearningProgress``."""
    from datetime import datetime, timezone

    from fastapi import APIRouter, HTTPException

    active_legacy = store or DiagnosticDagStore()
    engine = DiagnosticDagEngine(active_legacy)
    router = APIRouter(
        prefix="/api/pentagram/diagnostic-dag",
        tags=["pentagram-diagnostic-dag"],
    )

    def _get_learning_store() -> Any:
        if learning_store is not None:
            return learning_store
        from deeptutor.learning.storage import LearningStore

        return LearningStore()

    @router.get("/{workspace_id}")
    async def get_diagnostic_dag(workspace_id: str) -> dict[str, Any]:
        return await asyncio.to_thread(
            load_unified_dag_view,
            workspace_id,
            learning_store=_get_learning_store(),
            legacy_store=active_legacy,
        )

    @router.put("/{workspace_id}/plan")
    async def update_diagnostic_dag_plan(
        workspace_id: str,
        request: PlanMermaidUpdateRequest,
    ) -> dict[str, Any]:
        from deeptutor.learning.models import LearningStage

        def _write() -> dict[str, Any]:
            ls = _get_learning_store()
            with ls.transaction(workspace_id, create=True) as tx:
                apply_mermaid_plan_to_progress(tx.progress, request.mermaid)
                if request.stage is not None:
                    tx.progress.current_stage = LearningStage(
                        _STAGE_TO_LEARNING_STAGE.get(request.stage, "explain")
                    )
                tx.emit("unified_harness.plan_updated", {"stage": request.stage or "plan"})
                return progress_to_dag_view(
                    tx.progress,
                    stage=request.stage or "plan",
                    workspace_id=workspace_id,
                )

        try:
            return await asyncio.to_thread(_write)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/{workspace_id}/stage")
    async def transition_diagnostic_dag_stage(
        workspace_id: str,
        request: StageTransitionRequest,
    ) -> dict[str, Any]:
        from deeptutor.learning.models import LearningStage

        def _transition() -> dict[str, Any]:
            ls = _get_learning_store()
            with ls.transaction(workspace_id, create=True) as tx:
                if request.mermaid:
                    apply_mermaid_plan_to_progress(tx.progress, request.mermaid)
                if request.stage in {"teach", "practice"} and not tx.progress.modules:
                    raise ValueError(
                        f"Cannot enter '{request.stage}' stage before a prerequisite DAG is planned."
                    )
                tx.progress.current_stage = LearningStage(
                    _STAGE_TO_LEARNING_STAGE.get(request.stage, "diagnostic")
                )
                tx.emit("unified_harness.stage_changed", {"stage": request.stage})
                return progress_to_dag_view(
                    tx.progress,
                    stage=request.stage,
                    workspace_id=workspace_id,
                )

        try:
            return await asyncio.to_thread(_transition)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/{workspace_id}/quiz-step")
    async def record_diagnostic_dag_quiz_step(
        workspace_id: str,
        request: QuizStepRequest,
    ) -> dict[str, Any]:
        from deeptutor.learning.models import KnowledgeType, LearningEvidence

        def _record() -> dict[str, Any]:
            ls = _get_learning_store()
            progress = ls.load(workspace_id)
            if progress is None or not progress.modules:
                state = engine.record_quiz_step(
                    workspace_id,
                    node_id=request.node_id,
                    outcome=request.outcome,
                    question_type=request.question_type,
                )
                view = state.derived_view()
                view["source"] = "legacy_fallback"
                return view
            with ls.transaction(workspace_id) as tx:
                valid = {kp.id for m in tx.progress.modules for kp in m.knowledge_points}
                if request.node_id not in valid:
                    raise ValueError(f"Unknown plan node id: {request.node_id!r}")
                score = (
                    0.95
                    if request.outcome == "verified"
                    else (
                        0.55
                        if request.outcome == "in_progress"
                        else (0.15 if request.outcome == "gap" else 0.5)
                    )
                )
                result = (
                    "correct" if score >= 0.85 else ("partial" if score >= 0.45 else "incorrect")
                )
                tx.progress.mastery_levels[request.node_id] = score
                if tx.progress.knowledge_types.get(request.node_id) in {
                    KnowledgeType.CONCEPT,
                    KnowledgeType.DESIGN,
                }:
                    tx.progress.qualitative_mastery[request.node_id] = result == "correct"
                if result == "incorrect":
                    tx.progress.stage_failure_notes[request.node_id] = "gap:quiz_step"
                elif result == "correct":
                    tx.progress.stage_failure_notes.pop(request.node_id, None)
                tx.progress.learning_evidence.append(
                    LearningEvidence(
                        knowledge_point_id=request.node_id,
                        source="diagnostic_dag",
                        assessment_type="quiz",
                        result=result,  # type: ignore[arg-type]
                        quality=score,
                    )
                )
                tx.emit("unified_harness.quiz_step", {"node_id": request.node_id, "result": result})
                return progress_to_dag_view(tx.progress, workspace_id=workspace_id)

        try:
            return await asyncio.to_thread(_record)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/{workspace_id}/practice-review")
    async def schedule_diagnostic_dag_practice(
        workspace_id: str,
        request: PracticeReviewRequest,
    ) -> dict[str, Any]:
        ts = request.now if request.now is not None else datetime.now(timezone.utc).timestamp()
        try:
            result = await asyncio.to_thread(
                engine.schedule_practice_review,
                workspace_id,
                node_id=request.node_id,
                rating=request.rating,
                now=ts,
                cards=request.cards,
                deck_name=request.deck_name,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        if request.push_anki and request.cards:
            result["anki"] = await AnkiConnectClient().push_cards(
                deck_name=request.deck_name,
                cards=request.cards,
                source_kind="diagnostic_dag",
                source_id=f"{workspace_id}:{request.node_id}",
            )
        return result

    @router.post("/{workspace_id}/export-obsidian")
    async def export_diagnostic_dag_obsidian(workspace_id: str) -> dict[str, Any]:
        view = await asyncio.to_thread(
            load_unified_dag_view,
            workspace_id,
            learning_store=_get_learning_store(),
            legacy_store=active_legacy,
        )
        mermaid = view["mermaid"]
        insight_like = {
            "id": f"dag-v{view['version']}",
            "source_id": f"dag-{workspace_id}",
            "transformation_id": "learnharness-diagnostic-dag",
            "title": f"Diagnostic DAG ({workspace_id})",
            "content": f"Stage: `{view['stage']}` (mode: `{view.get('mode', 'study')}`)\n\n```mermaid\n{mermaid}```\n",
            "url": f"deeptutor://diagnostic-dag/{workspace_id}",
        }
        return await export_insight_to_obsidian_and_rag(insight_like)

    return router


def mount_diagnostic_dag_routes(app: FastAPI) -> bool:
    """Mount ``/api/pentagram/diagnostic-dag/*`` on *app*."""
    app.include_router(create_diagnostic_dag_router())
    logger.info("Pentagram Diagnostic DAG routes mounted at /api/pentagram/diagnostic-dag/*")
    return True
