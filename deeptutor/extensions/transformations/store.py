"""SQLite persistence for Pentagram Transformations and Insight Cards.

Uses ``aiosqlite`` against ``data/user/transformations.db`` (or an explicit
``db_path`` for tests) and seeds five built-in transformations on first init.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from typing import Any
import uuid

import aiosqlite

from deeptutor.services.path_service import get_path_service

DEFAULT_TRANSFORMATIONS: tuple[dict[str, Any], ...] = (
    {
        "id": "builtin-dense-summary",
        "name": "dense_summary",
        "title": "Dense Summary",
        "description": "High-signal executive summary preserving concrete claims, numbers, and caveats.",
        "prompt": (
            "Write a dense, information-rich summary of the source below. Preserve concrete "
            "mechanisms, quantitative results, definitions, and limitations. Avoid filler."
        ),
        "apply_default": 1,
    },
    {
        "id": "builtin-key-insights",
        "name": "key_insights",
        "title": "Key Insights",
        "description": "Extract non-obvious takeaways, mental models, and actionable principles.",
        "prompt": (
            "Extract the 5 to 10 most important insights from the source below as concise "
            "bullet points. For each insight, state the core claim and why it matters."
        ),
        "apply_default": 0,
    },
    {
        "id": "builtin-paper-analysis",
        "name": "paper_analysis",
        "title": "Paper Analysis",
        "description": "Structured research breakdown: problem, method, evidence, and failure modes.",
        "prompt": (
            "Analyze the paper or technical source below with sections for: "
            "(1) Research Question & Gap, (2) Method & Architecture, (3) Key Evidence & Metrics, "
            "(4) Assumptions & Limitations, and (5) Open Questions."
        ),
        "apply_default": 0,
    },
    {
        "id": "builtin-reflection-questions",
        "name": "reflection_questions",
        "title": "Reflection Questions",
        "description": "Diagnostic retrieval and synthesis questions to test active understanding.",
        "prompt": (
            "Generate 5 thought-provoking reflection and retrieval-practice questions grounded in "
            "the source below. Include brief grading criteria or key points under each question."
        ),
        "apply_default": 0,
    },
    {
        "id": "builtin-youtube-watch-or-skip",
        "name": "youtube_watch_or_skip",
        "title": "YouTube Watch-or-Skip Triage",
        "description": "Decide whether a video is worth watching in full and list clickable ?t= timestamps.",
        "prompt": (
            "Evaluate this video transcript and produce:\n"
            "1. **Verdict**: WATCH IN FULL, SKIM CHAPTERS, or SKIP (with a 2-sentence justification).\n"
            "2. **Core Takeaways**: 3–5 concise bullets.\n"
            "3. **Timestamped Highlights**: Bullet list with clickable `?t=<seconds>` links "
            "(for example `[02:15](?t=135) — Key derivation`) pointing to the highest-signal segments."
        ),
        "apply_default": 0,
    },
)

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS transformations (
    id TEXT PRIMARY KEY,
    name TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    prompt TEXT NOT NULL,
    apply_default INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS source_insights (
    id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL,
    transformation_id TEXT NOT NULL,
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    url TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_source_insights_source_id ON source_insights(source_id);
"""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def default_transformations_db_path() -> Path:
    """Resolve ``data/user/transformations.db`` without hardcoding user paths."""
    return get_path_service().user_data_dir / "transformations.db"


def _row_to_transformation(row: aiosqlite.Row) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "name": str(row["name"]),
        "title": str(row["title"]),
        "description": str(row["description"]),
        "prompt": str(row["prompt"]),
        "apply_default": bool(row["apply_default"]),
        "created_at": str(row["created_at"]),
        "updated_at": str(row["updated_at"]),
    }


def _row_to_insight(row: aiosqlite.Row) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "source_id": str(row["source_id"]),
        "transformation_id": str(row["transformation_id"]),
        "title": str(row["title"]),
        "content": str(row["content"]),
        "url": str(row["url"]),
        "created_at": str(row["created_at"]),
    }


class TransformationStore:
    """Async SQLite store for transformations and generated source insight cards."""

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
        """Create tables if missing and seed the five built-in transformations once."""
        if self._initialized:
            return
        async with self._connect() as conn:
            await conn.executescript(_SCHEMA_SQL)
            now = _utc_now()
            for item in DEFAULT_TRANSFORMATIONS:
                await conn.execute(
                    """
                    INSERT OR IGNORE INTO transformations
                        (id, name, title, description, prompt, apply_default, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item["id"],
                        item["name"],
                        item["title"],
                        item["description"],
                        item["prompt"],
                        int(item["apply_default"]),
                        now,
                        now,
                    ),
                )
            await conn.commit()
        self._initialized = True

    async def list_transformations(self) -> list[dict[str, Any]]:
        await self.ensure_initialized()
        async with self._connect() as conn:
            cursor = await conn.execute(
                "SELECT * FROM transformations ORDER BY apply_default DESC, name ASC"
            )
            rows = await cursor.fetchall()
            return [_row_to_transformation(row) for row in rows]

    async def get_transformation(self, transformation_id: str) -> dict[str, Any] | None:
        await self.ensure_initialized()
        async with self._connect() as conn:
            cursor = await conn.execute(
                "SELECT * FROM transformations WHERE id = ?", (transformation_id,)
            )
            row = await cursor.fetchone()
            return _row_to_transformation(row) if row is not None else None

    async def get_transformation_by_name(self, name: str) -> dict[str, Any] | None:
        await self.ensure_initialized()
        async with self._connect() as conn:
            cursor = await conn.execute("SELECT * FROM transformations WHERE name = ?", (name,))
            row = await cursor.fetchone()
            return _row_to_transformation(row) if row is not None else None

    async def create_transformation(
        self,
        *,
        name: str,
        title: str,
        prompt: str,
        description: str = "",
        apply_default: bool = False,
    ) -> dict[str, Any]:
        await self.ensure_initialized()
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("Transformation name must not be empty.")
        clean_title = title.strip() or clean_name
        clean_prompt = prompt.strip()
        if not clean_prompt:
            raise ValueError("Transformation prompt must not be empty.")

        tid = f"tr-{uuid.uuid4().hex[:12]}"
        now = _utc_now()
        try:
            async with self._connect() as conn:
                await conn.execute(
                    """
                    INSERT INTO transformations
                        (id, name, title, description, prompt, apply_default, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        tid,
                        clean_name,
                        clean_title,
                        description.strip(),
                        clean_prompt,
                        int(bool(apply_default)),
                        now,
                        now,
                    ),
                )
                await conn.commit()
        except sqlite3.IntegrityError as exc:
            raise ValueError(f"Transformation with name {clean_name!r} already exists.") from exc
        created = await self.get_transformation(tid)
        assert created is not None
        return created

    async def update_transformation(
        self,
        transformation_id: str,
        *,
        name: str | None = None,
        title: str | None = None,
        description: str | None = None,
        prompt: str | None = None,
        apply_default: bool | None = None,
    ) -> dict[str, Any] | None:
        await self.ensure_initialized()
        existing = await self.get_transformation(transformation_id)
        if existing is None:
            return None

        new_name = existing["name"] if name is None else name.strip()
        new_title = existing["title"] if title is None else title.strip()
        new_description = existing["description"] if description is None else description.strip()
        new_prompt = existing["prompt"] if prompt is None else prompt.strip()
        new_default = existing["apply_default"] if apply_default is None else bool(apply_default)
        if not new_name or not new_prompt:
            raise ValueError("Transformation name and prompt must remain non-empty.")

        now = _utc_now()
        try:
            async with self._connect() as conn:
                await conn.execute(
                    """
                    UPDATE transformations
                    SET name = ?, title = ?, description = ?, prompt = ?, apply_default = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        new_name,
                        new_title or new_name,
                        new_description,
                        new_prompt,
                        int(new_default),
                        now,
                        transformation_id,
                    ),
                )
                await conn.commit()
        except sqlite3.IntegrityError as exc:
            raise ValueError(f"Transformation with name {new_name!r} already exists.") from exc
        return await self.get_transformation(transformation_id)

    async def delete_transformation(self, transformation_id: str) -> bool:
        await self.ensure_initialized()
        async with self._connect() as conn:
            cursor = await conn.execute(
                "DELETE FROM transformations WHERE id = ?", (transformation_id,)
            )
            await conn.commit()
            return cursor.rowcount > 0

    async def save_insight(
        self,
        *,
        source_id: str,
        transformation_id: str,
        title: str,
        content: str,
        url: str = "",
    ) -> dict[str, Any]:
        await self.ensure_initialized()
        clean_source = source_id.strip()
        if not clean_source:
            raise ValueError("source_id must not be empty.")
        insight_id = f"ins-{uuid.uuid4().hex[:12]}"
        now = _utc_now()
        async with self._connect() as conn:
            await conn.execute(
                """
                INSERT INTO source_insights
                    (id, source_id, transformation_id, title, content, url, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    insight_id,
                    clean_source,
                    transformation_id.strip(),
                    title.strip() or clean_source,
                    content,
                    url.strip(),
                    now,
                ),
            )
            await conn.commit()
        created = await self.get_insight(insight_id)
        assert created is not None
        return created

    async def get_insight(self, insight_id: str) -> dict[str, Any] | None:
        await self.ensure_initialized()
        async with self._connect() as conn:
            cursor = await conn.execute(
                "SELECT * FROM source_insights WHERE id = ?", (insight_id,)
            )
            row = await cursor.fetchone()
            return _row_to_insight(row) if row is not None else None

    async def list_insights_for_source(self, source_id: str) -> list[dict[str, Any]]:
        await self.ensure_initialized()
        async with self._connect() as conn:
            cursor = await conn.execute(
                "SELECT * FROM source_insights WHERE source_id = ? ORDER BY created_at DESC",
                (source_id,),
            )
            rows = await cursor.fetchall()
            return [_row_to_insight(row) for row in rows]

    async def delete_insight(self, insight_id: str) -> bool:
        await self.ensure_initialized()
        async with self._connect() as conn:
            cursor = await conn.execute(
                "DELETE FROM source_insights WHERE id = ?", (insight_id,)
            )
            await conn.commit()
            return cursor.rowcount > 0
