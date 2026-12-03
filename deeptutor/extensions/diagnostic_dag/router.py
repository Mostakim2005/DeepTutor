"""FastAPI router for Workspace Diagnostic DAG views, FSRS Practice, and Obsidian export."""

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

if TYPE_CHECKING:
    from fastapi import APIRouter, FastAPI

logger = logging.getLogger(__name__)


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
) -> APIRouter:
    """Create the ``/api/pentagram/diagnostic-dag`` router."""
    from datetime import datetime, timezone
    from fastapi import APIRouter, HTTPException

    active_store = store or DiagnosticDagStore()
    engine = DiagnosticDagEngine(active_store)
    router = APIRouter(
        prefix="/api/pentagram/diagnostic-dag",
        tags=["pentagram-diagnostic-dag"],
    )

    @router.get("/{workspace_id}")
    async def get_diagnostic_dag(workspace_id: str) -> dict[str, Any]:
        state = await asyncio.to_thread(active_store.load, workspace_id)
        return state.derived_view()

    @router.put("/{workspace_id}/plan")
    async def update_diagnostic_dag_plan(
        workspace_id: str,
        request: PlanMermaidUpdateRequest,
    ) -> dict[str, Any]:
        try:
            state = await asyncio.to_thread(
                active_store.set_plan_from_mermaid,
                workspace_id,
                request.mermaid,
            )
            if request.stage is not None and request.stage != state.stage:
                state = await asyncio.to_thread(
                    engine.transition_stage,
                    workspace_id,
                    request.stage,
                )
            return state.derived_view()
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/{workspace_id}/stage")
    async def transition_diagnostic_dag_stage(
        workspace_id: str,
        request: StageTransitionRequest,
    ) -> dict[str, Any]:
        try:
            state = await asyncio.to_thread(
                engine.transition_stage,
                workspace_id,
                request.stage,
                mermaid_plan=request.mermaid,
            )
            return state.derived_view()
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/{workspace_id}/quiz-step")
    async def record_diagnostic_dag_quiz_step(
        workspace_id: str,
        request: QuizStepRequest,
    ) -> dict[str, Any]:
        try:
            state = await asyncio.to_thread(
                engine.record_quiz_step,
                workspace_id,
                node_id=request.node_id,
                outcome=request.outcome,
                question_type=request.question_type,
            )
            return state.derived_view()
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
        state = await asyncio.to_thread(active_store.load, workspace_id)
        mermaid = state.to_mermaid()
        insight_like = {
            "id": f"dag-v{state.plan.version}",
            "source_id": f"dag-{workspace_id}",
            "transformation_id": "learnharness-diagnostic-dag",
            "title": f"Diagnostic DAG ({workspace_id})",
            "content": f"Stage: `{state.stage}`\n\n```mermaid\n{mermaid}```\n",
            "url": f"deeptutor://diagnostic-dag/{workspace_id}",
        }
        return await export_insight_to_obsidian_and_rag(insight_like)

    return router


def mount_diagnostic_dag_routes(app: FastAPI) -> bool:
    """Mount ``/api/pentagram/diagnostic-dag/*`` on *app*."""
    app.include_router(create_diagnostic_dag_router())
    logger.info("Pentagram Diagnostic DAG routes mounted at /api/pentagram/diagnostic-dag/*")
    return True
