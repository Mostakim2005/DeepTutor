"""Unit tests for Pentagram Wave 2 study snapshot ingestion."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from deeptutor.extensions.pentagram.snapshots import (
    StudySnapshotStore,
    create_pentagram_snapshot_router,
    normalize_mastery_depth,
    parse_snapshot_markdown,
)
from deeptutor.learning.models import (
    KnowledgePoint,
    KnowledgeType,
    LearningModule,
    LearningProgress,
)
from deeptutor.learning.storage import LearningStore


def test_parse_markdown_snapshot_and_normalize_depth() -> None:
    assert normalize_mastery_depth("proficient") == 0.8
    assert normalize_mastery_depth(75) == 0.75
    assert normalize_mastery_depth("60%") == 0.6

    md = """---
xref_id: xref_opamps_01
cluster_slug: analog-opamps
title: Op-Amp Ideal Analysis
mastery_depth: developing
last_studied_at: 2026-10-01T10:00:00+00:00
notebooklm_media_refs:
  - E:/Books/_notebooklm/analog-opamps/overview.mp3
---

# Op-Amp Ideal Analysis

## Weak Spots
- Virtual short validity with positive feedback
- Slew-rate distortion limits

## Preferred Analogies
- Negative feedback acts like a thermostat keeping V+ and V- equal
"""
    parsed = parse_snapshot_markdown(md)
    assert parsed["xref_id"] == "xref_opamps_01"
    assert parsed["cluster_slug"] == "analog-opamps"
    assert parsed["mastery_depth"] == 0.5
    assert len(parsed["weak_spots"]) == 2
    assert len(parsed["preferred_analogies"]) == 1
    assert parsed["notebooklm_media_refs"] == ["E:/Books/_notebooklm/analog-opamps/overview.mp3"]


def test_snapshot_store_staleness_and_learning_progress_sync(tmp_path: Path) -> None:
    snap_store = StudySnapshotStore(tmp_path / "snapshots.sqlite3")
    learn_store = LearningStore(root=tmp_path / "learning")
    learn_store.save(
        LearningProgress(
            book_id="analog-1",
            modules=[
                LearningModule(
                    id="m1",
                    name="Op-Amps",
                    order=1,
                    knowledge_points=[
                        KnowledgePoint(
                            id="kp_vshort",
                            name="Virtual Short",
                            type=KnowledgeType.CONCEPT,
                            module_id="m1",
                        )
                    ],
                )
            ],
        )
    )

    old_date = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
    fresh_date = datetime.now(timezone.utc).isoformat()

    ingested = snap_store.ingest(
        {
            "xref_id": "xref_old_1",
            "cluster_slug": "analog-opamps",
            "title": "Virtual Short Snapshot",
            "mastery_depth": 0.65,
            "last_studied_at": old_date,
            "weak_spots": ["Confuses virtual short with virtual ground"],
            "preferred_analogies": ["Balance scale analogy"],
            "topics": [{"id": "kp_vshort", "name": "Virtual Short", "mastery_depth": 0.65}],
            "path_id": "analog-1",
        },
        learning_store=learn_store,
    )
    assert ingested["is_stale"] is True
    assert ingested["learning_updates"] >= 2

    snap_store.ingest(
        {
            "xref_id": "xref_fresh_1",
            "cluster_slug": "analog-opamps",
            "title": "Fresh Snapshot",
            "mastery_depth": 0.9,
            "last_studied_at": fresh_date,
        }
    )

    stale = snap_store.list_snapshots(stale_only=True)
    assert [s["xref_id"] for s in stale] == ["xref_old_1"]

    loaded = learn_store.load("analog-1")
    assert loaded is not None
    assert loaded.mastery_levels["kp_vshort"] == 0.65
    assert loaded.learner_profile is not None
    assert loaded.learner_profile.teaching_observations


def test_snapshot_router_http(tmp_path: Path) -> None:
    import pytest

    fastapi = pytest.importorskip("fastapi")
    testclient = pytest.importorskip("fastapi.testclient")

    app = fastapi.FastAPI()
    app.include_router(
        create_pentagram_snapshot_router(store=StudySnapshotStore(tmp_path / "s.db"))
    )
    client = testclient.TestClient(app)

    resp = client.post(
        "/api/pentagram/snapshots/ingest",
        json={
            "xref_id": "xref_http_1",
            "cluster_slug": "em-waves",
            "title": "Maxwell Waves",
            "mastery_depth": 0.72,
        },
    )
    assert resp.status_code == 200
    assert resp.json()["xref_id"] == "xref_http_1"

    listing = client.get("/api/pentagram/snapshots?cluster_slug=em-waves")
    assert listing.status_code == 200
    assert listing.json()["count"] == 1
