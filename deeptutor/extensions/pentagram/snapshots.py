"""Wave 2 one-shot study snapshot ingestion (Gemini Notebook / Antigravity -> DeepTutor).

Accepts Markdown (with YAML frontmatter) or JSON study snapshot bundles linked
by ``xref_id`` and ``cluster_slug``, persists per-topic mastery depth, staleness
timestamps, weak spots, preferred analogies, and ``E:\\Books\\_notebooklm\\``
media references in SQLite WAL storage, and optionally projects updates into a
canonical ``LearningProgress`` path.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import logging
from pathlib import Path
import re
import sqlite3
import time
from typing import TYPE_CHECKING, Any

import yaml

if TYPE_CHECKING:
    from fastapi import APIRouter, FastAPI

logger = logging.getLogger(__name__)

DEFAULT_STALE_AFTER_DAYS = 14.0

_DEPTH_LABEL_TO_FLOAT: dict[str, float] = {
    "unseen": 0.0,
    "none": 0.0,
    "novice": 0.2,
    "exposed": 0.25,
    "beginner": 0.3,
    "familiar": 0.45,
    "developing": 0.5,
    "working": 0.65,
    "proficient": 0.8,
    "solid": 0.85,
    "mastered": 0.95,
    "verified": 1.0,
}

_FRONTMATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*\n?", re.DOTALL)

_SNAPSHOT_SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA busy_timeout = 5000;
PRAGMA synchronous = NORMAL;

CREATE TABLE IF NOT EXISTS study_snapshots (
    xref_id TEXT PRIMARY KEY,
    cluster_slug TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL DEFAULT '',
    source_app TEXT NOT NULL DEFAULT 'gemini-notebook',
    source_uri TEXT NOT NULL DEFAULT '',
    mastery_depth REAL NOT NULL DEFAULT 0.0,
    last_studied_at TEXT NOT NULL DEFAULT '',
    last_studied_epoch REAL NOT NULL DEFAULT 0.0,
    weak_spots_json TEXT NOT NULL DEFAULT '[]',
    preferred_analogies_json TEXT NOT NULL DEFAULT '[]',
    media_refs_json TEXT NOT NULL DEFAULT '[]',
    topics_json TEXT NOT NULL DEFAULT '[]',
    quiz_items_json TEXT NOT NULL DEFAULT '[]',
    summary TEXT NOT NULL DEFAULT '',
    raw_format TEXT NOT NULL DEFAULT 'json',
    path_id TEXT NOT NULL DEFAULT '',
    ingested_at TEXT NOT NULL,
    updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_study_snapshots_cluster
    ON study_snapshots(cluster_slug, last_studied_epoch ASC);
CREATE INDEX IF NOT EXISTS idx_study_snapshots_studied
    ON study_snapshots(last_studied_epoch ASC);
"""


def default_snapshots_db_path() -> Path:
    from deeptutor.services.path_service import get_path_service

    return get_path_service().get_workspace_dir() / "pentagram_snapshots.sqlite3"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _parse_epoch(raw: Any) -> tuple[str, float]:
    if raw is None or raw == "":
        now_iso = _utc_now_iso()
        return now_iso, time.time()
    if isinstance(raw, (int, float)):
        ts = float(raw)
        iso = datetime.fromtimestamp(ts, tz=timezone.utc).replace(microsecond=0).isoformat()
        return iso, ts
    text = str(raw).strip()
    if not text:
        now_iso = _utc_now_iso()
        return now_iso, time.time()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.replace(microsecond=0).isoformat(), dt.timestamp()
    except ValueError:
        now_iso = _utc_now_iso()
        return now_iso, time.time()


def normalize_mastery_depth(value: Any) -> float:
    """Normalize numeric (0..1 or 0..100) or qualitative mastery depth to 0.0..1.0."""
    if value is None or value == "":
        return 0.0
    if isinstance(value, (int, float)):
        num = float(value)
        if num > 1.0:
            num = num / 100.0
        return round(min(1.0, max(0.0, num)), 4)
    text = str(value).strip().lower()
    if text in _DEPTH_LABEL_TO_FLOAT:
        return _DEPTH_LABEL_TO_FLOAT[text]
    try:
        num = float(text.rstrip("%"))
        if "%" in text or num > 1.0:
            num = num / 100.0
        return round(min(1.0, max(0.0, num)), 4)
    except ValueError:
        return 0.0


def _as_str_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(x).strip() for x in value if str(x).strip()]
    if isinstance(value, str) and value.strip():
        return [line.strip(" -*\t") for line in value.splitlines() if line.strip(" -*\t")]
    return []


def _extract_markdown_section_bullets(body: str, heading_keywords: tuple[str, ...]) -> list[str]:
    items: list[str] = []
    in_section = False
    for raw_line in body.splitlines():
        line = raw_line.strip()
        if line.startswith("#"):
            title = line.lstrip("#").strip().lower()
            in_section = any(kw in title for kw in heading_keywords)
            continue
        if in_section and (line.startswith("- ") or line.startswith("* ")):
            cleaned = line[2:].strip()
            if cleaned and cleaned not in items:
                items.append(cleaned)
    return items


def parse_snapshot_markdown(text: str) -> dict[str, Any]:
    """Parse a Gemini Notebook / Obsidian Markdown study snapshot with YAML frontmatter."""
    match = _FRONTMATTER_RE.match(text or "")
    fm: dict[str, Any] = {}
    body = text or ""
    if match:
        try:
            loaded = yaml.safe_load(match.group(1))
            if isinstance(loaded, dict):
                fm = loaded
        except yaml.YAMLError:
            fm = {}
        body = text[match.end() :]

    weak_spots = _as_str_list(fm.get("weak_spots")) or _extract_markdown_section_bullets(
        body, ("weak spot", "gaps", "misconception", "missed")
    )
    preferred_analogies = _as_str_list(
        fm.get("preferred_analogies")
    ) or _extract_markdown_section_bullets(body, ("analog", "explanation", "intuition"))
    media_refs = _as_str_list(fm.get("notebooklm_media_refs") or fm.get("media_refs"))
    raw_topics = fm.get("topics")
    topics = raw_topics if isinstance(raw_topics, list) else []
    raw_quiz = fm.get("quiz_items")
    quiz_items = raw_quiz if isinstance(raw_quiz, list) else []

    title = str(fm.get("title") or "").strip()
    if not title:
        for line in body.splitlines():
            if line.strip().startswith("# "):
                title = line.strip()[2:].strip()
                break

    return {
        "xref_id": str(fm.get("xref_id") or "").strip(),
        "cluster_slug": str(fm.get("cluster_slug") or "").strip(),
        "title": title,
        "source_app": str(fm.get("source_app") or "gemini-notebook").strip(),
        "source_uri": str(fm.get("source_uri") or "").strip(),
        "mastery_depth": normalize_mastery_depth(fm.get("mastery_depth", fm.get("mastery", 0.0))),
        "last_studied_at": fm.get("last_studied_at") or fm.get("updated_at") or fm.get("date"),
        "weak_spots": weak_spots,
        "preferred_analogies": preferred_analogies,
        "notebooklm_media_refs": media_refs,
        "topics": topics,
        "quiz_items": quiz_items,
        "summary": body.strip(),
        "raw_format": "markdown",
    }


def _normalize_snapshot_dict(raw: dict[str, Any]) -> dict[str, Any]:
    cluster_slug = str(raw.get("cluster_slug") or "").strip()
    title = str(raw.get("title") or cluster_slug or "Study Snapshot").strip()
    xref_id = str(raw.get("xref_id") or "").strip()
    if not xref_id:
        digest = hashlib.sha256(f"{cluster_slug}:{title}".encode("utf-8")).hexdigest()[:12]
        prefix = re.sub(r"[^a-z0-9_-]", "-", cluster_slug.lower()).strip("-") or "general"
        xref_id = f"xref_snapshot_{prefix}_{digest}"

    studied_iso, studied_epoch = _parse_epoch(
        raw.get("last_studied_at") or raw.get("updated_at") or raw.get("date")
    )

    topics: list[dict[str, Any]] = []
    for entry in raw.get("topics") or []:
        if isinstance(entry, str) and entry.strip():
            topics.append(
                {
                    "name": entry.strip(),
                    "mastery_depth": normalize_mastery_depth(raw.get("mastery_depth")),
                }
            )
        elif isinstance(entry, dict):
            name = str(
                entry.get("name") or entry.get("knowledge_point_id") or entry.get("id") or ""
            ).strip()
            if not name:
                continue
            t_iso, t_epoch = _parse_epoch(entry.get("last_studied_at") or studied_iso)
            topics.append(
                {
                    "id": str(entry.get("knowledge_point_id") or entry.get("id") or "").strip(),
                    "name": name,
                    "mastery_depth": normalize_mastery_depth(
                        entry.get("mastery_depth", entry.get("mastery", raw.get("mastery_depth")))
                    ),
                    "last_studied_at": t_iso,
                    "last_studied_epoch": t_epoch,
                    "weak_spots": _as_str_list(entry.get("weak_spots")),
                    "preferred_analogies": _as_str_list(entry.get("preferred_analogies")),
                }
            )

    return {
        "xref_id": xref_id,
        "cluster_slug": cluster_slug,
        "title": title,
        "source_app": str(raw.get("source_app") or "gemini-notebook").strip(),
        "source_uri": str(raw.get("source_uri") or "").strip(),
        "mastery_depth": normalize_mastery_depth(raw.get("mastery_depth", raw.get("mastery", 0.0))),
        "last_studied_at": studied_iso,
        "last_studied_epoch": studied_epoch,
        "weak_spots": _as_str_list(raw.get("weak_spots")),
        "preferred_analogies": _as_str_list(raw.get("preferred_analogies")),
        "notebooklm_media_refs": _as_str_list(
            raw.get("notebooklm_media_refs") or raw.get("media_refs")
        ),
        "topics": topics,
        "quiz_items": list(raw.get("quiz_items") or [])
        if isinstance(raw.get("quiz_items"), list)
        else [],
        "summary": str(raw.get("summary") or "").strip(),
        "raw_format": str(raw.get("raw_format") or "json"),
        "path_id": str(raw.get("path_id") or "").strip(),
    }


def _row_to_snapshot(
    row: sqlite3.Row,
    *,
    now_ts: float | None = None,
    stale_after_days: float = DEFAULT_STALE_AFTER_DAYS,
) -> dict[str, Any]:
    ref_ts = now_ts if now_ts is not None else time.time()
    studied_epoch = float(row["last_studied_epoch"] or 0.0)
    stale_days = (
        round(max(0.0, (ref_ts - studied_epoch) / 86400.0), 2) if studied_epoch > 0 else 0.0
    )
    return {
        "xref_id": str(row["xref_id"]),
        "cluster_slug": str(row["cluster_slug"]),
        "title": str(row["title"]),
        "source_app": str(row["source_app"]),
        "source_uri": str(row["source_uri"]),
        "mastery_depth": float(row["mastery_depth"]),
        "last_studied_at": str(row["last_studied_at"]),
        "last_studied_epoch": studied_epoch,
        "stale_days": stale_days,
        "is_stale": stale_days >= stale_after_days,
        "weak_spots": json.loads(row["weak_spots_json"] or "[]"),
        "preferred_analogies": json.loads(row["preferred_analogies_json"] or "[]"),
        "notebooklm_media_refs": json.loads(row["media_refs_json"] or "[]"),
        "topics": json.loads(row["topics_json"] or "[]"),
        "quiz_items": json.loads(row["quiz_items_json"] or "[]"),
        "summary": str(row["summary"]),
        "raw_format": str(row["raw_format"]),
        "path_id": str(row["path_id"]),
        "ingested_at": str(row["ingested_at"]),
    }


def _sync_snapshot_into_learning_progress(
    snapshot: dict[str, Any],
    *,
    learning_store: Any,
    path_id: str,
) -> int:
    """Optionally project snapshot analogies/depth/weak spots into ``LearningProgress``."""
    from deeptutor.learning.models import LearnerProfile, LearningEvidence, TeachingObservation

    updated = 0
    try:
        with learning_store.transaction(path_id) as tx:
            progress = tx.progress
            kp_ids: dict[str, str] = {}
            for module in progress.modules:
                for kp in module.knowledge_points:
                    kp_ids[kp.id] = kp.id
                    kp_ids[kp.name.lower()] = kp.id

            if progress.learner_profile is None:
                progress.learner_profile = LearnerProfile()

            for analogy in snapshot["preferred_analogies"]:
                key = f"snapshot:{snapshot['xref_id']}:{hashlib.sha256(analogy.encode('utf-8')).hexdigest()[:8]}"
                if key not in progress.learner_profile.teaching_observations:
                    target_kp = next(iter(kp_ids.values()), snapshot["cluster_slug"] or "cluster")
                    progress.learner_profile.teaching_observations[key] = TeachingObservation(
                        knowledge_point_id=target_kp,
                        text=analogy[:400],
                        basis="learner_report",
                        strategy="preferred_analogy",
                        outcome="helped",
                        evidence=f"snapshot:{snapshot['xref_id']}"[:300],
                    )
                    updated += 1

            existing_ev_ids = {
                ev.evidence_id for ev in progress.learning_evidence if ev.evidence_id
            }
            for topic in snapshot["topics"]:
                lookup = (topic.get("id") or topic.get("name") or "").strip()
                kp_id = kp_ids.get(lookup) or kp_ids.get(lookup.lower())
                if not kp_id:
                    continue
                depth = float(topic.get("mastery_depth", snapshot["mastery_depth"]))
                ev_id = f"snapshot:{snapshot['xref_id']}:{kp_id}"
                if ev_id not in existing_ev_ids:
                    result = (
                        "correct" if depth >= 0.7 else ("partial" if depth >= 0.35 else "incorrect")
                    )
                    progress.learning_evidence.append(
                        LearningEvidence(
                            evidence_id=ev_id,
                            knowledge_point_id=kp_id,
                            timestamp=float(
                                topic.get("last_studied_epoch") or snapshot["last_studied_epoch"]
                            ),
                            source="gemini_notebook_snapshot",
                            assessment_type="qualitative",
                            result=result,
                            quality=depth,
                            feedback="; ".join(topic.get("weak_spots") or snapshot["weak_spots"])[
                                :400
                            ],
                        )
                    )
                    existing_ev_ids.add(ev_id)
                    updated += 1
                if kp_id not in progress.mastery_levels or depth > progress.mastery_levels[kp_id]:
                    progress.mastery_levels[kp_id] = depth
                    updated += 1

            if updated:
                tx.emit(
                    "pentagram.snapshot_ingested",
                    {
                        "xref_id": snapshot["xref_id"],
                        "cluster_slug": snapshot["cluster_slug"],
                        "updates": updated,
                    },
                )
    except KeyError:
        logger.debug(
            "Snapshot target path_id %r not found; stored in snapshot ledger only.", path_id
        )
    return updated


class StudySnapshotStore:
    """SQLite WAL store for Wave 2 concept-cluster study snapshots."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else default_snapshots_db_path()
        self._initialized = False

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    def ensure_initialized(self) -> None:
        if self._initialized and self.db_path.exists():
            return
        with self._connect() as conn:
            conn.executescript(_SNAPSHOT_SCHEMA_SQL)
            conn.commit()
        self._initialized = True

    def ingest(
        self,
        payload: dict[str, Any] | str,
        *,
        format_hint: str | None = None,
        learning_store: Any = None,
        path_id: str | None = None,
        stale_after_days: float = DEFAULT_STALE_AFTER_DAYS,
    ) -> dict[str, Any]:
        """Ingest one Markdown or JSON study snapshot (idempotent upsert by ``xref_id``)."""
        self.ensure_initialized()
        if isinstance(payload, str):
            stripped = payload.lstrip()
            use_json = (format_hint == "json") or (format_hint is None and stripped.startswith("{"))
            raw = json.loads(stripped) if use_json else parse_snapshot_markdown(payload)
            if not isinstance(raw, dict):
                raise ValueError(
                    "Snapshot payload must decode to a JSON object or Markdown frontmatter."
                )
        elif isinstance(payload, dict):
            raw = dict(payload)
            if "markdown" in raw and isinstance(raw["markdown"], str) and not raw.get("xref_id"):
                parsed = parse_snapshot_markdown(raw["markdown"])
                raw = {
                    **parsed,
                    **{k: v for k, v in raw.items() if k != "markdown" and v not in (None, "")},
                }
        else:
            raise ValueError("Unsupported snapshot payload type.")

        if path_id:
            raw["path_id"] = path_id
        snap = _normalize_snapshot_dict(raw)
        now_ts = time.time()
        ingested_at = _utc_now_iso()

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO study_snapshots (
                    xref_id, cluster_slug, title, source_app, source_uri,
                    mastery_depth, last_studied_at, last_studied_epoch,
                    weak_spots_json, preferred_analogies_json, media_refs_json,
                    topics_json, quiz_items_json, summary, raw_format,
                    path_id, ingested_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(xref_id) DO UPDATE SET
                    cluster_slug = excluded.cluster_slug,
                    title = excluded.title,
                    source_app = excluded.source_app,
                    source_uri = excluded.source_uri,
                    mastery_depth = excluded.mastery_depth,
                    last_studied_at = excluded.last_studied_at,
                    last_studied_epoch = excluded.last_studied_epoch,
                    weak_spots_json = excluded.weak_spots_json,
                    preferred_analogies_json = excluded.preferred_analogies_json,
                    media_refs_json = excluded.media_refs_json,
                    topics_json = excluded.topics_json,
                    quiz_items_json = excluded.quiz_items_json,
                    summary = excluded.summary,
                    raw_format = excluded.raw_format,
                    path_id = CASE WHEN excluded.path_id != '' THEN excluded.path_id ELSE study_snapshots.path_id END,
                    ingested_at = excluded.ingested_at,
                    updated_at = excluded.updated_at
                """,
                (
                    snap["xref_id"],
                    snap["cluster_slug"],
                    snap["title"],
                    snap["source_app"],
                    snap["source_uri"],
                    snap["mastery_depth"],
                    snap["last_studied_at"],
                    snap["last_studied_epoch"],
                    json.dumps(snap["weak_spots"], ensure_ascii=False),
                    json.dumps(snap["preferred_analogies"], ensure_ascii=False),
                    json.dumps(snap["notebooklm_media_refs"], ensure_ascii=False),
                    json.dumps(snap["topics"], ensure_ascii=False),
                    json.dumps(snap["quiz_items"], ensure_ascii=False),
                    snap["summary"],
                    snap["raw_format"],
                    snap["path_id"],
                    ingested_at,
                    now_ts,
                ),
            )
            conn.commit()
            row = conn.execute(
                "SELECT * FROM study_snapshots WHERE xref_id = ?",
                (snap["xref_id"],),
            ).fetchone()

        learning_updates = 0
        target_path_id = snap["path_id"]
        if learning_store is not None and target_path_id:
            learning_updates = _sync_snapshot_into_learning_progress(
                snap, learning_store=learning_store, path_id=target_path_id
            )

        out = _row_to_snapshot(row, now_ts=now_ts, stale_after_days=stale_after_days)
        out["learning_updates"] = learning_updates
        return out

    def list_snapshots(
        self,
        *,
        cluster_slug: str | None = None,
        xref_id: str | None = None,
        stale_only: bool = False,
        stale_after_days: float = DEFAULT_STALE_AFTER_DAYS,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        self.ensure_initialized()
        clauses: list[str] = []
        params: list[Any] = []
        if cluster_slug:
            clauses.append("cluster_slug = ?")
            params.append(cluster_slug.strip())
        if xref_id:
            clauses.append("xref_id = ?")
            params.append(xref_id.strip())
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM study_snapshots {where} ORDER BY last_studied_epoch ASC LIMIT ?"
        params.append(max(1, min(int(limit), 500)))
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        now_ts = time.time()
        items = [
            _row_to_snapshot(row, now_ts=now_ts, stale_after_days=stale_after_days) for row in rows
        ]
        if stale_only:
            items = [item for item in items if item["is_stale"]]
        return items

    def get_snapshot(
        self,
        xref_id: str,
        *,
        stale_after_days: float = DEFAULT_STALE_AFTER_DAYS,
    ) -> dict[str, Any] | None:
        self.ensure_initialized()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM study_snapshots WHERE xref_id = ?", (xref_id.strip(),)
            ).fetchone()
        if row is None:
            return None
        return _row_to_snapshot(row, stale_after_days=stale_after_days)


def create_pentagram_snapshot_router(
    *,
    store: StudySnapshotStore | None = None,
    learning_store: Any = None,
) -> APIRouter:
    """Create ``/api/pentagram/snapshots`` router."""
    from fastapi import APIRouter, HTTPException, Query

    active_store = store or StudySnapshotStore()
    router = APIRouter(prefix="/api/pentagram/snapshots", tags=["pentagram-snapshots"])

    @router.post("/ingest")
    async def ingest_snapshot(payload: dict[str, Any]) -> dict[str, Any]:
        try:
            active_learning = learning_store
            path_id = str(payload.get("path_id") or "").strip() or None
            if active_learning is None and path_id:
                from deeptutor.learning.storage import LearningStore

                active_learning = LearningStore()
            return active_store.ingest(
                payload,
                learning_store=active_learning,
                path_id=path_id,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.get("")
    async def list_snapshots(
        cluster_slug: str | None = Query(default=None),
        xref_id: str | None = Query(default=None),
        stale_only: bool = Query(default=False),
        stale_after_days: float = Query(default=DEFAULT_STALE_AFTER_DAYS, ge=0.0),
        limit: int = Query(default=100, ge=1, le=500),
    ) -> dict[str, Any]:
        items = active_store.list_snapshots(
            cluster_slug=cluster_slug,
            xref_id=xref_id,
            stale_only=stale_only,
            stale_after_days=stale_after_days,
            limit=limit,
        )
        return {"count": len(items), "snapshots": items}

    return router


def mount_pentagram_snapshot_routes(app: FastAPI) -> bool:
    """Mount ``/api/pentagram/snapshots/*`` on *app*."""
    app.include_router(create_pentagram_snapshot_router())
    logger.info("Pentagram study snapshot routes mounted at /api/pentagram/snapshots/*")
    return True
