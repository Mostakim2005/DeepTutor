"""Today's Study Queue aggregator and 20-minute active session launcher.

Aggregates canonical state across:
  1. Active prerequisite frontier node (``LearningStore`` + ``policy.next_objective``)
  2. Overdue FSRS reviews & Anki mobile leech gaps
  3. Untriaged YouTube queue items (``YouTubeQueueLedger``)
  4. Stale concept-cluster study snapshots (``StudySnapshotStore``)
"""

from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from fastapi import APIRouter, FastAPI

logger = logging.getLogger(__name__)


def build_study_queue(
    *,
    learning_store: Any = None,
    youtube_ledger: Any = None,
    snapshot_store: Any = None,
    now: float | None = None,
    stale_after_days: float = 14.0,
) -> dict[str, Any]:
    """Build Today's Study Queue summary and a 20-minute active session plan."""
    moment = time.time() if now is None else now
    frontier: dict[str, Any] | None = None
    overdue_reviews: list[dict[str, Any]] = []
    anki_leeches: list[dict[str, Any]] = []

    if learning_store is not None:
        from deeptutor.learning.policy import due_reviews

        for path_id in learning_store.list_all():
            progress = learning_store.load(path_id)
            if progress is None:
                continue
            for task in due_reviews(progress, now=moment):
                item = {
                    "path_id": path_id,
                    "knowledge_point_id": task.knowledge_point_id,
                    "due_at": task.due_at,
                    "priority": task.priority,
                    "reason": task.reason,
                }
                if "anki_leech" in (task.reason or ""):
                    anki_leeches.append(item)
                else:
                    overdue_reviews.append(item)
            if frontier is None and progress.modules:
                from deeptutor.extensions.unified_harness.diagnostic import frontier_unlocked_nodes
                from deeptutor.learning.policy import find_knowledge_point

                unlocked = frontier_unlocked_nodes(progress)
                if unlocked:
                    kp_id = unlocked[0]
                    kp_obj, _mid, mod_name = find_knowledge_point(progress, kp_id)
                    frontier = {
                        "path_id": path_id,
                        "action": "study",
                        "knowledge_point_id": kp_id,
                        "knowledge_point_name": kp_obj.name if kp_obj else kp_id,
                        "module_name": mod_name,
                        "reason": "Next unlocked prerequisite frontier objective.",
                    }

    overdue_reviews.sort(key=lambda r: (-int(r.get("priority", 0)), float(r.get("due_at", 0.0))))

    untriaged_youtube: list[dict[str, Any]] = []
    if youtube_ledger is not None and hasattr(youtube_ledger, "list_recent"):
        try:
            import asyncio

            try:
                asyncio.get_running_loop()
            except RuntimeError:
                untriaged_youtube = asyncio.run(youtube_ledger.list_recent(limit=10))
        except Exception as exc:
            logger.debug("Skipping YouTube queue fetch in study queue: %s", exc)

    stale_clusters: list[dict[str, Any]] = []
    if snapshot_store is not None:
        try:
            stale_clusters = [
                {
                    "xref_id": s["xref_id"],
                    "cluster_slug": s["cluster_slug"],
                    "title": s["title"],
                    "stale_days": s["stale_days"],
                    "mastery_depth": s["mastery_depth"],
                }
                for s in snapshot_store.list_snapshots(
                    stale_only=True, stale_after_days=stale_after_days, limit=10
                )
            ]
        except Exception as exc:
            logger.debug("Skipping stale snapshot fetch in study queue: %s", exc)

    # Build balanced 20-minute active session plan
    blocks: list[dict[str, Any]] = []
    remaining = 20
    if anki_leeches or overdue_reviews:
        mins = min(7, remaining)
        blocks.append(
            {
                "minutes": mins,
                "kind": "reviews",
                "label": f"Clear {len(anki_leeches)} leech + {len(overdue_reviews[:5])} overdue FSRS items",
            }
        )
        remaining -= mins
    if frontier is not None and remaining > 0:
        mins = min(10 if remaining >= 10 else remaining, remaining)
        blocks.append(
            {
                "minutes": mins,
                "kind": "frontier",
                "label": f"Advance frontier: {frontier['knowledge_point_name'] or frontier['knowledge_point_id']}",
                "path_id": frontier["path_id"],
                "knowledge_point_id": frontier["knowledge_point_id"],
            }
        )
        remaining -= mins
    if stale_clusters and remaining > 0:
        mins = min(3, remaining)
        blocks.append(
            {
                "minutes": mins,
                "kind": "stale_refresh",
                "label": f"Refresh stale cluster: {stale_clusters[0]['title']}",
                "cluster_slug": stale_clusters[0]["cluster_slug"],
            }
        )
        remaining -= mins
    if untriaged_youtube and remaining > 0:
        blocks.append(
            {
                "minutes": remaining,
                "kind": "youtube_triage",
                "label": f"Triage {len(untriaged_youtube)} queued video(s)",
            }
        )
        remaining = 0
    if not blocks:
        blocks.append(
            {
                "minutes": 20,
                "kind": "explore",
                "label": "Start a new mastery diagnostic probe",
            }
        )

    launch_url = (
        f"/learning/mastery?path={frontier['path_id']}"
        if frontier is not None
        else "/learning/mastery"
    )
    return {
        "generated_at": moment,
        "frontier": frontier,
        "overdue_reviews": overdue_reviews[:10],
        "overdue_count": len(overdue_reviews),
        "anki_leeches": anki_leeches[:10],
        "leech_count": len(anki_leeches),
        "untriaged_youtube": untriaged_youtube,
        "youtube_count": len(untriaged_youtube),
        "stale_clusters": stale_clusters,
        "stale_count": len(stale_clusters),
        "session_plan": {
            "duration_minutes": 20,
            "blocks": blocks,
            "launch_url": launch_url,
        },
    }


def create_study_queue_router(
    *,
    learning_store: Any = None,
    youtube_ledger: Any = None,
    snapshot_store: Any = None,
) -> APIRouter:
    from fastapi import APIRouter

    router = APIRouter(prefix="/api/pentagram", tags=["pentagram-study-queue"])

    @router.get("/study-queue")
    async def get_study_queue() -> dict[str, Any]:
        ls = learning_store
        if ls is None:
            from deeptutor.learning.storage import LearningStore

            ls = LearningStore()
        snaps = snapshot_store
        if snaps is None:
            from deeptutor.extensions.pentagram.snapshots import StudySnapshotStore

            snaps = StudySnapshotStore()
        yt = youtube_ledger
        if yt is None:
            from deeptutor.extensions.youtube_queue.router import YouTubeQueueLedger

            yt = YouTubeQueueLedger()
        yt_items: list[dict[str, Any]] = []
        if hasattr(yt, "list_recent"):
            try:
                yt_items = await yt.list_recent(limit=10)
            except Exception:
                yt_items = []
        result = build_study_queue(
            learning_store=ls,
            youtube_ledger=None,
            snapshot_store=snaps,
        )
        result["untriaged_youtube"] = yt_items
        result["youtube_count"] = len(yt_items)
        return result

    return router


def mount_study_queue_routes(app: FastAPI) -> bool:
    app.include_router(create_study_queue_router())
    logger.info("Today's Study Queue route mounted at /api/pentagram/study-queue")
    return True
