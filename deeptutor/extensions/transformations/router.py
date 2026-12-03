"""FastAPI router for Pentagram Transformations & Insight Cards."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, Field

from deeptutor.extensions.transformations.export_bridge import (
    export_insight_to_obsidian_and_rag,
)
from deeptutor.extensions.transformations.runner import run_transformation
from deeptutor.extensions.transformations.store import TransformationStore

if TYPE_CHECKING:
    from fastapi import APIRouter, FastAPI

logger = logging.getLogger(__name__)


class TransformationCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    title: str = Field(default="", max_length=200)
    description: str = Field(default="", max_length=1000)
    prompt: str = Field(min_length=1, max_length=20_000)
    apply_default: bool = False


class TransformationUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    title: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=1000)
    prompt: str | None = Field(default=None, min_length=1, max_length=20_000)
    apply_default: bool | None = None


class TransformationExecuteRequest(BaseModel):
    source_id: str = Field(min_length=1, max_length=256)
    content: str = Field(min_length=1, max_length=500_000)
    transformation_id: str | None = Field(default=None, max_length=120)
    transformation_name: str | None = Field(default=None, max_length=120)
    title: str = Field(default="", max_length=300)
    url: str = Field(default="", max_length=2048)


class InsightExportRequest(BaseModel):
    vault_name: str = Field(default="Nihon", max_length=120)


def create_transformations_router(store: TransformationStore | None = None) -> APIRouter:
    """Create the ``/api/pentagram/transformations`` router backed by ``store``."""
    from fastapi import APIRouter, HTTPException

    active_store = store or TransformationStore()
    router = APIRouter(
        prefix="/api/pentagram/transformations",
        tags=["pentagram-transformations"],
    )

    @router.get("")
    @router.get("/", include_in_schema=False)
    async def list_transformations() -> list[dict[str, Any]]:
        return await active_store.list_transformations()

    @router.post("", status_code=201)
    @router.post("/", status_code=201, include_in_schema=False)
    async def create_transformation(request: TransformationCreateRequest) -> dict[str, Any]:
        try:
            return await active_store.create_transformation(
                name=request.name,
                title=request.title,
                description=request.description,
                prompt=request.prompt,
                apply_default=request.apply_default,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.put("/{transformation_id}")
    async def update_transformation(
        transformation_id: str,
        request: TransformationUpdateRequest,
    ) -> dict[str, Any]:
        try:
            updated = await active_store.update_transformation(
                transformation_id,
                name=request.name,
                title=request.title,
                description=request.description,
                prompt=request.prompt,
                apply_default=request.apply_default,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if updated is None:
            raise HTTPException(status_code=404, detail="Transformation not found.")
        return updated

    @router.delete("/{transformation_id}")
    async def delete_transformation(transformation_id: str) -> dict[str, Any]:
        deleted = await active_store.delete_transformation(transformation_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Transformation not found.")
        return {"deleted": True, "id": transformation_id}

    @router.post("/execute")
    async def execute_transformation(request: TransformationExecuteRequest) -> dict[str, Any]:
        if not request.transformation_id and not request.transformation_name:
            raise HTTPException(
                status_code=400,
                detail="Provide transformation_id or transformation_name.",
            )
        try:
            return await run_transformation(
                store=active_store,
                source_id=request.source_id,
                input_text=request.content,
                transformation_id=request.transformation_id,
                transformation_name=request.transformation_name,
                title=request.title,
                url=request.url,
            )
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.get("/insights/{source_id}")
    async def list_source_insights(source_id: str) -> list[dict[str, Any]]:
        return await active_store.list_insights_for_source(source_id)

    @router.post("/insights/{insight_id}/export-obsidian")
    async def export_insight_to_obsidian(
        insight_id: str,
        request: InsightExportRequest | None = None,
    ) -> dict[str, Any]:
        insight = await active_store.get_insight(insight_id)
        if insight is None:
            raise HTTPException(status_code=404, detail="Insight not found.")
        vault_name = request.vault_name if request else "Nihon"
        return await export_insight_to_obsidian_and_rag(insight, vault_name=vault_name)

    return router


def mount_transformations_routes(
    app: FastAPI,
    *,
    store: TransformationStore | None = None,
) -> bool:
    """Mount ``/api/pentagram/transformations/*`` on *app*."""
    app.include_router(create_transformations_router(store=store))
    logger.info("Pentagram Transformations routes mounted at /api/pentagram/transformations/*")
    return True
