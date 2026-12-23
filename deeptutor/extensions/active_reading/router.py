"""FastAPI router for Active Reading highlights, cloze/occlusion extraction, cluster packs, and promotion gate."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING, Any

from deeptutor.extensions.active_reading.extraction import (
    HighlightQueueStore,
    build_gaussboard_deeplink,
    build_image_occlusion_card,
    build_mermaid_manager_deeplink,
    export_cluster_pack,
    extract_cloze_cards,
    validate_cluster_pack,
)
from deeptutor.extensions.active_reading.promotion_gate import promote_staging_note
from deeptutor.extensions.pentagram.snapshots import StudySnapshotStore

if TYPE_CHECKING:
    from fastapi import APIRouter, FastAPI

logger = logging.getLogger(__name__)


def create_active_reading_router(
    *,
    highlight_store: HighlightQueueStore | None = None,
    snapshot_store: StudySnapshotStore | None = None,
    vault_dir: Path | str | None = None,
) -> APIRouter:
    from fastapi import APIRouter, HTTPException, Query

    highlights = highlight_store or HighlightQueueStore()
    snapshots = snapshot_store or StudySnapshotStore()
    router = APIRouter(prefix="/api/pentagram/active-reading", tags=["pentagram-active-reading"])

    @router.post("/highlights")
    async def add_highlight(payload: dict[str, Any]) -> dict[str, Any]:
        try:
            return highlights.add_highlight(
                source_id=str(payload.get("source_id") or "source"),
                excerpt=str(payload.get("excerpt") or ""),
                page_number=int(payload.get("page_number") or 1),
                paragraph_index=int(payload.get("paragraph_index") or 0),
                note=str(payload.get("note") or ""),
                cluster_slug=str(payload.get("cluster_slug") or ""),
                xref_id=str(payload.get("xref_id") or ""),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.get("/highlights")
    async def list_highlights(
        cluster_slug: str | None = Query(default=None),
        untriaged_only: bool = Query(default=False),
        limit: int = Query(default=100, ge=1, le=500),
    ) -> dict[str, Any]:
        items = highlights.list_highlights(
            cluster_slug=cluster_slug,
            untriaged_only=untriaged_only,
            limit=limit,
        )
        return {"count": len(items), "highlights": items}

    @router.post("/cloze-cards")
    async def build_cloze(payload: dict[str, Any]) -> dict[str, Any]:
        cards = extract_cloze_cards(
            str(payload.get("text") or ""),
            source_id=str(payload.get("source_id") or "source"),
            page_number=int(payload.get("page_number") or 1),
            xref_id=str(payload.get("xref_id") or ""),
            deck_name=str(payload.get("deck_name") or "DeepTutor::Reading"),
        )
        return {"count": len(cards), "cards": cards}

    @router.post("/image-occlusion")
    async def build_occlusion(payload: dict[str, Any]) -> dict[str, Any]:
        return build_image_occlusion_card(
            image_ref=str(payload.get("image_ref") or ""),
            source_id=str(payload.get("source_id") or "source"),
            page_number=int(payload.get("page_number") or 1),
            masks=list(payload.get("masks") or []),
            label=str(payload.get("label") or ""),
            xref_id=str(payload.get("xref_id") or ""),
        )

    @router.post("/cluster-pack/export")
    async def export_pack(payload: dict[str, Any]) -> dict[str, Any]:
        slug = str(payload.get("cluster_slug") or "").strip()
        if not slug:
            raise HTTPException(status_code=400, detail="cluster_slug is required.")
        return export_cluster_pack(
            slug,
            highlights=highlights.list_highlights(cluster_slug=slug),
            snapshots=snapshots.list_snapshots(cluster_slug=slug),
            gaussboard_ids=list(payload.get("gaussboard_ids") or []),
            diagram_paths=list(payload.get("diagram_paths") or []),
        )

    @router.post("/cluster-pack/import")
    async def import_pack(payload: dict[str, Any]) -> dict[str, Any]:
        try:
            pack = validate_cluster_pack(payload)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        hl_added = 0
        for hl in pack["highlights"]:
            if isinstance(hl, dict) and str(hl.get("excerpt") or "").strip():
                highlights.add_highlight(
                    source_id=str(hl.get("source_id") or pack["cluster_slug"]),
                    excerpt=str(hl["excerpt"]),
                    page_number=int(hl.get("page_number") or 1),
                    paragraph_index=int(hl.get("paragraph_index") or 0),
                    note=str(hl.get("note") or ""),
                    cluster_slug=pack["cluster_slug"],
                    xref_id=str(hl.get("xref_id") or ""),
                )
                hl_added += 1
        snap_added = 0
        for snap in pack["snapshots"]:
            if isinstance(snap, dict):
                snapshots.ingest(
                    {**snap, "cluster_slug": snap.get("cluster_slug") or pack["cluster_slug"]}
                )
                snap_added += 1
        return {
            "cluster_slug": pack["cluster_slug"],
            "highlights_imported": hl_added,
            "snapshots_imported": snap_added,
        }

    @router.post("/promote-staging-note")
    async def promote_note(payload: dict[str, Any]) -> dict[str, Any]:
        rel_path = str(payload.get("rel_path") or "").strip()
        if not rel_path:
            raise HTTPException(status_code=400, detail="rel_path is required.")
        return promote_staging_note(
            rel_path,
            list(payload.get("answers") or []),
            gate_enabled=bool(payload.get("gate_enabled", True)),
            vault_dir=vault_dir,
        )

    @router.get("/deep-links")
    async def deep_links(
        board_id: str | None = Query(default=None),
        diagram_path: str | None = Query(default=None),
    ) -> dict[str, str]:
        out: dict[str, str] = {}
        if board_id:
            out["gaussboard"] = build_gaussboard_deeplink(board_id)
        if diagram_path:
            out["mermaid_manager"] = build_mermaid_manager_deeplink(diagram_path)
        return out

    return router


def mount_active_reading_routes(app: FastAPI) -> bool:
    app.include_router(create_active_reading_router())
    logger.info("Active Reading routes mounted at /api/pentagram/active-reading/*")
    return True
