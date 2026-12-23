"""Loopback-only Pentagram YouTube queue receiver for Web Clipper Manager."""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import logging
from pathlib import Path
from typing import TYPE_CHECKING, Any

import aiosqlite
from pydantic import BaseModel, Field

from deeptutor.extensions.transformations.export_bridge import export_insight_to_obsidian_and_rag
from deeptutor.extensions.transformations.runner import CompleteFunc, run_transformation
from deeptutor.extensions.transformations.store import (
    TransformationStore,
    default_transformations_db_path,
)
from deeptutor.extensions.youtube_queue.extractor import (
    ExtractedVideoTranscript,
    extract_youtube_transcript,
)

if TYPE_CHECKING:
    from fastapi import APIRouter, FastAPI, Request
else:
    try:
        from fastapi import Request
    except ImportError:  # pragma: no cover
        Request = Any  # type: ignore[assignment,misc]

logger = logging.getLogger(__name__)

_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "::1", "localhost", "testclient"})

_QUEUE_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS youtube_ingest_ledger (
    video_id TEXT PRIMARY KEY,
    url TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    transformation_name TEXT NOT NULL,
    method TEXT NOT NULL DEFAULT '',
    insight_id TEXT NOT NULL,
    obsidian_uri TEXT NOT NULL DEFAULT '',
    rag_ingested INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);
"""

ExtractorFunc = Callable[[str, str], Awaitable[ExtractedVideoTranscript]]
ExportFunc = Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]


class YouTubeIngestRequest(BaseModel):
    url: str = Field(min_length=1, max_length=2048)
    transformation_name: str = Field(default="youtube_watch_or_skip", max_length=120)
    language: str = Field(default="en", max_length=32)
    force: bool = False


class YouTubeQueueRequest(BaseModel):
    urls: list[str] = Field(min_length=1, max_length=100)
    transformation_name: str = Field(default="youtube_watch_or_skip", max_length=120)
    language: str = Field(default="en", max_length=32)
    force: bool = False


class YouTubeQueueLedger:
    """Idempotent SQLite ledger keyed by YouTube ``video_id``."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else default_transformations_db_path()
        self._initialized = False

    @asynccontextmanager
    async def _connect(self) -> AsyncIterator[aiosqlite.Connection]:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        async with aiosqlite.connect(str(self.db_path)) as conn:
            conn.row_factory = aiosqlite.Row
            yield conn

    async def ensure_initialized(self) -> None:
        if self._initialized:
            return
        async with self._connect() as conn:
            await conn.executescript(_QUEUE_SCHEMA_SQL)
            await conn.commit()
        self._initialized = True

    async def get_by_video_id(self, video_id: str) -> dict[str, Any] | None:
        await self.ensure_initialized()
        async with self._connect() as conn:
            cursor = await conn.execute(
                "SELECT * FROM youtube_ingest_ledger WHERE video_id = ?",
                (video_id,),
            )
            row = await cursor.fetchone()
            if row is None:
                return None
            return {
                "video_id": str(row["video_id"]),
                "url": str(row["url"]),
                "title": str(row["title"]),
                "transformation_name": str(row["transformation_name"]),
                "method": str(row["method"]),
                "insight_id": str(row["insight_id"]),
                "obsidian_uri": str(row["obsidian_uri"]),
                "rag_ingested": bool(row["rag_ingested"]),
                "updated_at": str(row["updated_at"]),
            }

    async def record(self, entry: dict[str, Any]) -> None:
        await self.ensure_initialized()
        now = datetime.now(timezone.utc).isoformat()
        async with self._connect() as conn:
            await conn.execute(
                """
                INSERT INTO youtube_ingest_ledger
                    (video_id, url, title, transformation_name, method, insight_id, obsidian_uri, rag_ingested, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(video_id) DO UPDATE SET
                    url = excluded.url,
                    title = excluded.title,
                    transformation_name = excluded.transformation_name,
                    method = excluded.method,
                    insight_id = excluded.insight_id,
                    obsidian_uri = excluded.obsidian_uri,
                    rag_ingested = excluded.rag_ingested,
                    updated_at = excluded.updated_at
                """,
                (
                    entry["video_id"],
                    entry["url"],
                    entry.get("title", ""),
                    entry.get("transformation_name", "youtube_watch_or_skip"),
                    entry.get("method", ""),
                    entry["insight_id"],
                    entry.get("obsidian_uri", ""),
                    int(bool(entry.get("rag_ingested", False))),
                    now,
                ),
            )
            await conn.commit()

    async def list_recent(self, *, limit: int = 20) -> list[dict[str, Any]]:
        """List recent YouTube queue ledger entries for Today's Study Queue."""
        await self.ensure_initialized()
        async with self._connect() as conn:
            cursor = await conn.execute(
                "SELECT * FROM youtube_ingest_ledger ORDER BY updated_at DESC LIMIT ?",
                (max(1, min(int(limit), 100)),),
            )
            rows = await cursor.fetchall()
            return [
                {
                    "video_id": str(row["video_id"]),
                    "url": str(row["url"]),
                    "title": str(row["title"]),
                    "transformation_name": str(row["transformation_name"]),
                    "method": str(row["method"]),
                    "insight_id": str(row["insight_id"]),
                    "obsidian_uri": str(row["obsidian_uri"]),
                    "rag_ingested": bool(row["rag_ingested"]),
                    "updated_at": str(row["updated_at"]),
                }
                for row in rows
            ]


async def ingest_youtube_url(
    *,
    url: str,
    store: TransformationStore,
    ledger: YouTubeQueueLedger,
    transformation_name: str = "youtube_watch_or_skip",
    language: str = "en",
    force: bool = False,
    extractor_func: ExtractorFunc | None = None,
    complete_func: CompleteFunc | None = None,
    export_func: ExportFunc | None = None,
) -> dict[str, Any]:
    """Ingest one YouTube URL idempotently by video ID."""
    from deeptutor.video_learning.service import parse_youtube_url

    parsed = parse_youtube_url(url)
    if not force:
        existing = await ledger.get_by_video_id(parsed.video_id)
        if existing is not None:
            return {
                "status": "already_ingested",
                "video_id": existing["video_id"],
                "insight_id": existing["insight_id"],
                "obsidian_uri": existing["obsidian_uri"],
                "method": existing["method"],
                "rag_ingested": existing["rag_ingested"],
            }

    extracted = (
        await extractor_func(parsed.canonical_url, language)
        if extractor_func is not None
        else await extract_youtube_transcript(parsed.canonical_url, language=language)
    )
    insight = await run_transformation(
        store=store,
        source_id=f"yt-{extracted.video_id}",
        input_text=extracted.transcript,
        transformation_name=transformation_name,
        title=extracted.title,
        url=extracted.canonical_url,
        complete_func=complete_func,
    )
    exported = (
        await export_func(insight)
        if export_func is not None
        else await export_insight_to_obsidian_and_rag(insight)
    )
    record = {
        "video_id": extracted.video_id,
        "url": extracted.canonical_url,
        "title": extracted.title,
        "transformation_name": transformation_name,
        "method": extracted.method,
        "insight_id": insight["id"],
        "obsidian_uri": exported.get("obsidian_uri", ""),
        "rag_ingested": bool(exported.get("rag_ingested", False)),
    }
    await ledger.record(record)
    return {
        "status": "ingested",
        "video_id": extracted.video_id,
        "insight_id": insight["id"],
        "obsidian_uri": exported.get("obsidian_uri", ""),
        "method": extracted.method,
        "rag_ingested": bool(exported.get("rag_ingested", False)),
    }


def _assert_loopback(request: Any) -> None:
    from fastapi import HTTPException

    host = getattr(getattr(request, "client", None), "host", None) or ""
    if host not in _LOOPBACK_HOSTS:
        raise HTTPException(
            status_code=403,
            detail="YouTube queue receiver only accepts loopback requests.",
        )


def create_youtube_queue_router(
    *,
    store: TransformationStore | None = None,
    ledger: YouTubeQueueLedger | None = None,
    extractor_func: ExtractorFunc | None = None,
    complete_func: CompleteFunc | None = None,
    export_func: ExportFunc | None = None,
) -> APIRouter:
    """Create the ``/api/pentagram/youtube`` router."""
    from fastapi import APIRouter, HTTPException

    active_store = store or TransformationStore()
    active_ledger = ledger or YouTubeQueueLedger(db_path=active_store.db_path)
    router = APIRouter(
        prefix="/api/pentagram/youtube",
        tags=["pentagram-youtube"],
    )

    @router.post("/ingest")
    async def ingest_youtube_video(
        request: Request,
        payload: YouTubeIngestRequest,
    ) -> dict[str, Any]:
        _assert_loopback(request)
        from deeptutor.video_learning.service import TimedMediaError

        try:
            return await ingest_youtube_url(
                url=payload.url,
                store=active_store,
                ledger=active_ledger,
                transformation_name=payload.transformation_name,
                language=payload.language,
                force=payload.force,
                extractor_func=extractor_func,
                complete_func=complete_func,
                export_func=export_func,
            )
        except TimedMediaError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @router.post("/queue")
    async def queue_youtube_videos(
        request: Request,
        payload: YouTubeQueueRequest,
    ) -> dict[str, Any]:
        _assert_loopback(request)
        results: list[dict[str, Any]] = []
        seen_in_batch: set[str] = set()
        for raw_url in payload.urls:
            from deeptutor.video_learning.service import TimedMediaError, parse_youtube_url

            try:
                parsed = parse_youtube_url(raw_url)
            except TimedMediaError as exc:
                results.append({"status": "error", "url": raw_url, "error": str(exc)})
                continue
            if parsed.video_id in seen_in_batch and not payload.force:
                existing = await active_ledger.get_by_video_id(parsed.video_id)
                if existing is not None:
                    results.append(
                        {
                            "status": "already_ingested",
                            "video_id": existing["video_id"],
                            "insight_id": existing["insight_id"],
                            "obsidian_uri": existing["obsidian_uri"],
                            "method": existing["method"],
                            "rag_ingested": existing["rag_ingested"],
                        }
                    )
                    continue
            seen_in_batch.add(parsed.video_id)
            try:
                res = await ingest_youtube_url(
                    url=raw_url,
                    store=active_store,
                    ledger=active_ledger,
                    transformation_name=payload.transformation_name,
                    language=payload.language,
                    force=payload.force,
                    extractor_func=extractor_func,
                    complete_func=complete_func,
                    export_func=export_func,
                )
                results.append(res)
            except Exception as exc:
                results.append(
                    {
                        "status": "error",
                        "video_id": parsed.video_id,
                        "url": raw_url,
                        "error": str(exc),
                    }
                )
        return {"count": len(results), "results": results}

    return router


def mount_youtube_queue_routes(app: FastAPI) -> bool:
    """Mount ``/api/pentagram/youtube/*`` on *app*."""
    app.include_router(create_youtube_queue_router())
    logger.info("Pentagram YouTube queue routes mounted at /api/pentagram/youtube/*")
    return True
