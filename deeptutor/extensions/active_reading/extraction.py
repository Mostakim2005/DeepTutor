"""Active reading cloze/image-occlusion extraction, highlight queue, cluster packs, and deep links."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from typing import Any
import urllib.parse

from deeptutor.extensions.pentagram.anki_proxy import (
    build_deeptutor_backlink,
    build_xref_id,
    normalize_anki_mathjax,
)

_HIGHLIGHT_SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA busy_timeout = 5000;
PRAGMA synchronous = NORMAL;

CREATE TABLE IF NOT EXISTS reading_highlights (
    id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL,
    page_number INTEGER NOT NULL DEFAULT 1,
    paragraph_index INTEGER NOT NULL DEFAULT 0,
    excerpt TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    cluster_slug TEXT NOT NULL DEFAULT '',
    xref_id TEXT NOT NULL,
    triaged INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_highlights_triaged
    ON reading_highlights(triaged, created_at DESC);
"""

_KEY_TERM_RE = re.compile(r"\*\*([^*]{2,60})\*\*|`([^`]{2,40})`")


def default_highlights_db_path() -> Path:
    from deeptutor.services.path_service import get_path_service

    return get_path_service().get_workspace_dir() / "active_reading.sqlite3"


def build_gaussboard_deeplink(
    board_id: str,
    *,
    obj_id: str = "",
    page: int | None = None,
) -> str:
    """Build canonical ``gaussboard://open?board=<id>&obj=<objId>&page=<n>`` URI."""
    params: dict[str, str] = {"board": board_id.strip()}
    if obj_id.strip():
        params["obj"] = obj_id.strip()
    if page is not None and page >= 1:
        params["page"] = str(int(page))
    return f"gaussboard://open?{urllib.parse.urlencode(params)}"


def build_mermaid_manager_deeplink(file_path: str) -> str:
    """Build canonical ``mermaid-manager://open?file=<encodedPath>`` URI."""
    encoded = urllib.parse.quote(file_path.replace("\\", "/").strip(), safe="")
    return f"mermaid-manager://open?file={encoded}"


def extract_cloze_cards(
    text: str,
    *,
    source_id: str,
    page_number: int = 1,
    xref_id: str = "",
    deck_name: str = "DeepTutor::Reading",
    max_cards: int = 12,
) -> list[dict[str, Any]]:
    """Extract Anki cloze cards with paragraph-level citations and ``deeptutor://`` backlinks."""
    clean_source = (source_id or "source").strip()
    backlink = build_deeptutor_backlink("note", clean_source)
    cards: list[dict[str, Any]] = []
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text or "") if p.strip()]

    for p_idx, para in enumerate(paragraphs, start=1):
        matches = list(_KEY_TERM_RE.finditer(para))
        if not matches:
            continue
        for m in matches:
            if len(cards) >= max_cards:
                return cards
            term = (m.group(1) or m.group(2) or "").strip()
            if not term:
                continue
            cloze_body = para[: m.start()] + f"{{{{c1::{term}}}}}" + para[m.end() :]
            card_idx = len(cards) + 1
            card_xref = xref_id or build_xref_id(
                "reading", f"{clean_source}-p{page_number}-par{p_idx}", card_idx, term
            )
            citation = f"{clean_source}#p{page_number}:para{p_idx}"
            cards.append(
                {
                    "deck_name": deck_name,
                    "model_name": "Cloze",
                    "xref_id": card_xref,
                    "deep_link": backlink,
                    "citation": citation,
                    "front": normalize_anki_mathjax(cloze_body),
                    "back": f"Citation: {citation}",
                    "tags": ["deeptutor", "active-reading", "cloze", f"src::{clean_source}"],
                }
            )
    return cards


def build_image_occlusion_card(
    *,
    image_ref: str,
    source_id: str,
    page_number: int,
    masks: list[dict[str, Any]],
    label: str = "",
    xref_id: str = "",
) -> dict[str, Any]:
    """Build a normalized image-occlusion card payload with provenance metadata."""
    clean_source = (source_id or "source").strip()
    resolved_xref = xref_id or build_xref_id(
        "occlusion", f"{clean_source}-p{page_number}", 1, image_ref
    )
    normalized_masks = []
    for idx, mask in enumerate(masks, start=1):
        normalized_masks.append(
            {
                "id": str(mask.get("id") or f"m{idx}"),
                "x": float(mask.get("x", 0.0)),
                "y": float(mask.get("y", 0.0)),
                "w": float(mask.get("w", 0.1)),
                "h": float(mask.get("h", 0.1)),
                "label": str(mask.get("label") or f"Mask {idx}"),
            }
        )
    return {
        "schemaVersion": 1,
        "kind": "image_occlusion",
        "xref_id": resolved_xref,
        "deep_link": build_deeptutor_backlink("note", clean_source),
        "citation": f"{clean_source}#p{page_number}",
        "image_ref": image_ref.strip(),
        "label": label.strip() or f"{clean_source} p.{page_number}",
        "masks": normalized_masks,
        "tags": ["deeptutor", "active-reading", "image-occlusion", f"src::{clean_source}"],
    }


def export_cluster_pack(
    cluster_slug: str,
    *,
    highlights: list[dict[str, Any]] | None = None,
    snapshots: list[dict[str, Any]] | None = None,
    gaussboard_ids: list[str] | None = None,
    diagram_paths: list[str] | None = None,
) -> dict[str, Any]:
    """Bundle a concept cluster's highlights, snapshots, and peer deep links for 1-click export."""
    slug = (cluster_slug or "general").strip()
    return {
        "schemaVersion": 1,
        "cluster_slug": slug,
        "exported_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "highlights": list(highlights or []),
        "snapshots": list(snapshots or []),
        "deep_links": {
            "gaussboard": [
                build_gaussboard_deeplink(bid) for bid in (gaussboard_ids or []) if bid.strip()
            ],
            "mermaid_manager": [
                build_mermaid_manager_deeplink(p) for p in (diagram_paths or []) if p.strip()
            ],
        },
    }


def validate_cluster_pack(pack: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(pack, dict) or int(pack.get("schemaVersion") or 0) != 1:
        raise ValueError("Cluster pack must be a JSON object with schemaVersion=1.")
    slug = str(pack.get("cluster_slug") or "").strip()
    if not slug:
        raise ValueError("Cluster pack requires a non-empty cluster_slug.")
    return {
        "cluster_slug": slug,
        "highlights": list(pack.get("highlights") or []),
        "snapshots": list(pack.get("snapshots") or []),
        "deep_links": dict(pack.get("deep_links") or {}),
    }


class HighlightQueueStore:
    """SQLite WAL store for incremental reading highlights with grounded citations."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else default_highlights_db_path()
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
            conn.executescript(_HIGHLIGHT_SCHEMA_SQL)
            conn.commit()
        self._initialized = True

    def add_highlight(
        self,
        *,
        source_id: str,
        excerpt: str,
        page_number: int = 1,
        paragraph_index: int = 0,
        note: str = "",
        cluster_slug: str = "",
        xref_id: str = "",
    ) -> dict[str, Any]:
        self.ensure_initialized()
        clean_excerpt = (excerpt or "").strip()
        if not clean_excerpt:
            raise ValueError("Highlight excerpt must not be empty.")
        hid = f"hl_{hashlib.sha256(f'{source_id}:{page_number}:{clean_excerpt}'.encode('utf-8')).hexdigest()[:12]}"
        resolved_xref = xref_id or build_xref_id(
            "highlight", source_id, max(1, page_number), clean_excerpt
        )
        now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO reading_highlights (
                    id, source_id, page_number, paragraph_index, excerpt, note,
                    cluster_slug, xref_id, triaged, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
                ON CONFLICT(id) DO UPDATE SET
                    note = excluded.note,
                    cluster_slug = excluded.cluster_slug
                """,
                (
                    hid,
                    source_id.strip(),
                    max(1, int(page_number)),
                    max(0, int(paragraph_index)),
                    clean_excerpt,
                    note.strip(),
                    cluster_slug.strip(),
                    resolved_xref,
                    now,
                ),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM reading_highlights WHERE id = ?", (hid,)).fetchone()
        return {
            **dict(row),
            "triaged": bool(row["triaged"]),
            "citation": f"{row['source_id']}#p{row['page_number']}:para{row['paragraph_index']}",
        }

    def list_highlights(
        self,
        *,
        cluster_slug: str | None = None,
        untriaged_only: bool = False,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        self.ensure_initialized()
        clauses: list[str] = []
        params: list[Any] = []
        if cluster_slug:
            clauses.append("cluster_slug = ?")
            params.append(cluster_slug.strip())
        if untriaged_only:
            clauses.append("triaged = 0")
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM reading_highlights {where} ORDER BY created_at DESC LIMIT ?"
        params.append(max(1, min(int(limit), 500)))
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [
            {
                **dict(r),
                "triaged": bool(r["triaged"]),
                "citation": f"{r['source_id']}#p{r['page_number']}:para{r['paragraph_index']}",
            }
            for r in rows
        ]

    def export_pack_json(self, cluster_slug: str) -> str:
        return json.dumps(
            export_cluster_pack(
                cluster_slug, highlights=self.list_highlights(cluster_slug=cluster_slug)
            ),
            indent=2,
            ensure_ascii=False,
        )
