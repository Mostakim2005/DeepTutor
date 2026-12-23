"""Cross-capability canonical learner model and atomic proposition graph.

Stores atomic propositions, recurring misconceptions, per-topic staleness,
preferred analogies, and cross-capability behavioral evidence (Chat, Solve,
Research, YouTube) in workspace-scoped SQLite WAL storage. Injects a compact
append-only runtime snapshot without mutating system prompt prefixes.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import logging
from pathlib import Path
import sqlite3
import time
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from fastapi import APIRouter, FastAPI

logger = logging.getLogger(__name__)

_SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA busy_timeout = 5000;
PRAGMA synchronous = NORMAL;

CREATE TABLE IF NOT EXISTS learner_propositions (
    id TEXT PRIMARY KEY,
    topic_id TEXT NOT NULL,
    cluster_slug TEXT NOT NULL DEFAULT '',
    statement TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'developing',
    mastery_depth REAL NOT NULL DEFAULT 0.5,
    last_studied_at TEXT NOT NULL,
    last_studied_epoch REAL NOT NULL,
    evidence_count INTEGER NOT NULL DEFAULT 1,
    source_capability TEXT NOT NULL DEFAULT 'mastery'
);
CREATE INDEX IF NOT EXISTS idx_learner_props_topic
    ON learner_propositions(topic_id, last_studied_epoch ASC);

CREATE TABLE IF NOT EXISTS learner_misconceptions (
    id TEXT PRIMARY KEY,
    topic_id TEXT NOT NULL,
    pattern TEXT NOT NULL,
    correction TEXT NOT NULL DEFAULT '',
    occurrences INTEGER NOT NULL DEFAULT 1,
    last_seen_at TEXT NOT NULL,
    resolved INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS learner_analogies (
    id TEXT PRIMARY KEY,
    topic_id TEXT NOT NULL,
    analogy TEXT NOT NULL,
    helped_count INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS learner_behavioral_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    capability TEXT NOT NULL,
    topic_id TEXT NOT NULL,
    outcome TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
"""


def default_learner_model_db_path() -> Path:
    from deeptutor.services.path_service import get_path_service

    return get_path_service().get_workspace_dir() / "learner_model.sqlite3"


def _utc_now() -> tuple[str, float]:
    ts = time.time()
    return datetime.fromtimestamp(ts, tz=timezone.utc).replace(microsecond=0).isoformat(), ts


def _stable_id(prefix: str, key: str) -> str:
    return f"{prefix}_{hashlib.sha256(key.encode('utf-8')).hexdigest()[:12]}"


class LearnerModelStore:
    """SQLite WAL store for cross-capability propositions, misconceptions, and analogies."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else default_learner_model_db_path()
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
            conn.executescript(_SCHEMA_SQL)
            conn.commit()
        self._initialized = True

    def upsert_proposition(
        self,
        *,
        topic_id: str,
        statement: str,
        status: str = "developing",
        mastery_depth: float = 0.5,
        cluster_slug: str = "",
        source_capability: str = "mastery",
        prop_id: str | None = None,
    ) -> dict[str, Any]:
        self.ensure_initialized()
        clean_status = (
            status if status in {"verified", "developing", "misconception"} else "developing"
        )
        depth = round(min(1.0, max(0.0, float(mastery_depth))), 4)
        now_iso, now_ts = _utc_now()
        pid = (prop_id or "").strip() or _stable_id(
            "prop", f"{topic_id}:{statement.lower().strip()}"
        )
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO learner_propositions (
                    id, topic_id, cluster_slug, statement, status, mastery_depth,
                    last_studied_at, last_studied_epoch, evidence_count, source_capability
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                ON CONFLICT(id) DO UPDATE SET
                    cluster_slug = CASE WHEN excluded.cluster_slug != '' THEN excluded.cluster_slug ELSE learner_propositions.cluster_slug END,
                    statement = excluded.statement,
                    status = excluded.status,
                    mastery_depth = excluded.mastery_depth,
                    last_studied_at = excluded.last_studied_at,
                    last_studied_epoch = excluded.last_studied_epoch,
                    evidence_count = learner_propositions.evidence_count + 1,
                    source_capability = excluded.source_capability
                """,
                (
                    pid,
                    topic_id.strip(),
                    cluster_slug.strip(),
                    statement.strip(),
                    clean_status,
                    depth,
                    now_iso,
                    now_ts,
                    source_capability.strip(),
                ),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM learner_propositions WHERE id = ?", (pid,)).fetchone()
        return dict(row)

    def record_misconception(
        self,
        *,
        topic_id: str,
        pattern: str,
        correction: str = "",
        resolved: bool = False,
    ) -> dict[str, Any]:
        self.ensure_initialized()
        mid = _stable_id("misc", f"{topic_id}:{pattern.lower().strip()}")
        now_iso, _now_ts = _utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO learner_misconceptions (
                    id, topic_id, pattern, correction, occurrences, last_seen_at, resolved
                ) VALUES (?, ?, ?, ?, 1, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    correction = CASE WHEN excluded.correction != '' THEN excluded.correction ELSE learner_misconceptions.correction END,
                    occurrences = learner_misconceptions.occurrences + 1,
                    last_seen_at = excluded.last_seen_at,
                    resolved = excluded.resolved
                """,
                (
                    mid,
                    topic_id.strip(),
                    pattern.strip(),
                    correction.strip(),
                    now_iso,
                    int(resolved),
                ),
            )
            conn.commit()
            row = conn.execute(
                "SELECT * FROM learner_misconceptions WHERE id = ?", (mid,)
            ).fetchone()
        return {**dict(row), "resolved": bool(row["resolved"])}

    def record_analogy(self, *, topic_id: str, analogy: str) -> dict[str, Any]:
        self.ensure_initialized()
        aid = _stable_id("analogy", f"{topic_id}:{analogy.lower().strip()}")
        now_iso, _now_ts = _utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO learner_analogies (id, topic_id, analogy, helped_count, updated_at)
                VALUES (?, ?, ?, 1, ?)
                ON CONFLICT(id) DO UPDATE SET
                    helped_count = learner_analogies.helped_count + 1,
                    updated_at = excluded.updated_at
                """,
                (aid, topic_id.strip(), analogy.strip(), now_iso),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM learner_analogies WHERE id = ?", (aid,)).fetchone()
        return dict(row)

    def record_behavioral_evidence(
        self,
        *,
        capability: str,
        topic_id: str,
        outcome: str,
        note: str = "",
        correction: str = "",
    ) -> dict[str, Any]:
        """Write back evidence observed outside Mastery (Chat, Solve, Research, YouTube)."""
        self.ensure_initialized()
        clean_outcome = (
            outcome if outcome in {"demonstrated", "missed", "clarified"} else "clarified"
        )
        now_iso, now_ts = _utc_now()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO learner_behavioral_events (capability, topic_id, outcome, note, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (capability.strip(), topic_id.strip(), clean_outcome, note.strip()[:500], now_iso),
            )
            event_id = int(cur.lastrowid)
            conn.commit()

        if clean_outcome == "missed" and note.strip():
            self.record_misconception(
                topic_id=topic_id, pattern=note.strip()[:240], correction=correction
            )
        elif clean_outcome == "demonstrated":
            self.upsert_proposition(
                topic_id=topic_id,
                statement=note.strip()[:240] or f"Demonstrated {topic_id} in {capability}",
                status="verified",
                mastery_depth=0.9,
                source_capability=capability,
            )

        return {
            "event_id": event_id,
            "capability": capability,
            "topic_id": topic_id,
            "outcome": clean_outcome,
            "created_at": now_iso,
            "epoch": now_ts,
        }

    def snapshot_data(self, *, limit: int = 5) -> dict[str, Any]:
        if not self.db_path.exists():
            return {"propositions": [], "misconceptions": [], "analogies": []}
        self.ensure_initialized()
        with self._connect() as conn:
            props = [
                dict(r)
                for r in conn.execute(
                    "SELECT topic_id, statement, status, mastery_depth, last_studied_at FROM learner_propositions ORDER BY last_studied_epoch DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            ]
            miscs = [
                dict(r)
                for r in conn.execute(
                    "SELECT topic_id, pattern, occurrences FROM learner_misconceptions WHERE resolved = 0 ORDER BY occurrences DESC, last_seen_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            ]
            analogies = [
                dict(r)
                for r in conn.execute(
                    "SELECT topic_id, analogy, helped_count FROM learner_analogies ORDER BY helped_count DESC, updated_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            ]
        return {"propositions": props, "misconceptions": miscs, "analogies": analogies}


def build_learner_model_snapshot(
    store: LearnerModelStore | None = None,
    *,
    max_chars: int = 900,
) -> str:
    """Render a compact append-only runtime snapshot string (empty if no learner data yet)."""
    try:
        active = store or LearnerModelStore()
        data = active.snapshot_data(limit=4)
    except Exception:
        return ""

    if not any((data["propositions"], data["misconceptions"], data["analogies"])):
        return ""

    lines = ["[Runtime context: learner_model_snapshot]"]
    if data["misconceptions"]:
        joined = "; ".join(f"{m['topic_id']}: {m['pattern']}" for m in data["misconceptions"])
        lines.append(f"Active misconceptions: {joined}")
    if data["propositions"]:
        joined = "; ".join(
            f"{p['topic_id']} ({p['status']}, {p['mastery_depth']:.2f})"
            for p in data["propositions"]
        )
        lines.append(f"Recent propositions: {joined}")
    if data["analogies"]:
        joined = "; ".join(f"{a['topic_id']}: {a['analogy']}" for a in data["analogies"])
        lines.append(f"Preferred analogies: {joined}")
    text = "\n".join(lines)
    return text[:max_chars] if len(text) > max_chars else text


def create_learner_model_router(*, store: LearnerModelStore | None = None) -> APIRouter:
    """Create ``/api/pentagram/learner-model`` router."""
    from fastapi import APIRouter, HTTPException

    active_store = store or LearnerModelStore()
    router = APIRouter(prefix="/api/pentagram/learner-model", tags=["pentagram-learner-model"])

    @router.get("/snapshot")
    async def get_learner_snapshot() -> dict[str, Any]:
        return {
            "data": active_store.snapshot_data(limit=10),
            "prompt_snapshot": build_learner_model_snapshot(active_store),
        }

    @router.post("/evidence")
    async def post_behavioral_evidence(payload: dict[str, Any]) -> dict[str, Any]:
        capability = str(payload.get("capability") or "").strip()
        topic_id = str(payload.get("topic_id") or "").strip()
        outcome = str(payload.get("outcome") or "clarified").strip()
        if not capability or not topic_id:
            raise HTTPException(status_code=400, detail="capability and topic_id are required.")
        return active_store.record_behavioral_evidence(
            capability=capability,
            topic_id=topic_id,
            outcome=outcome,
            note=str(payload.get("note") or ""),
            correction=str(payload.get("correction") or ""),
        )

    @router.post("/propositions")
    async def post_proposition(payload: dict[str, Any]) -> dict[str, Any]:
        topic_id = str(payload.get("topic_id") or "").strip()
        statement = str(payload.get("statement") or "").strip()
        if not topic_id or not statement:
            raise HTTPException(status_code=400, detail="topic_id and statement are required.")
        return active_store.upsert_proposition(
            topic_id=topic_id,
            statement=statement,
            status=str(payload.get("status") or "developing"),
            mastery_depth=float(payload.get("mastery_depth") or 0.5),
            cluster_slug=str(payload.get("cluster_slug") or ""),
            source_capability=str(payload.get("source_capability") or "mastery"),
        )

    return router


def mount_learner_model_routes(app: FastAPI) -> bool:
    app.include_router(create_learner_model_router())
    logger.info("Learner model routes mounted at /api/pentagram/learner-model/*")
    return True
