"""Batch 4 tests: Cross-capability learner model, active reading extraction & 3q promotion gate, and Today's Study Queue."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import time

import pytest

from deeptutor.extensions.active_reading import (
    HighlightQueueStore,
    build_gaussboard_deeplink,
    build_image_occlusion_card,
    build_mermaid_manager_deeplink,
    create_active_reading_router,
    evaluate_promotion_gate,
    export_cluster_pack,
    extract_cloze_cards,
    promote_staging_note,
    validate_cluster_pack,
)
from deeptutor.extensions.pentagram.snapshots import StudySnapshotStore
from deeptutor.extensions.pentagram.study_queue import build_study_queue, create_study_queue_router
from deeptutor.extensions.unified_harness.learner_model import (
    LearnerModelStore,
    build_learner_model_snapshot,
    create_learner_model_router,
)
from deeptutor.learning.models import (
    KnowledgePoint,
    KnowledgeType,
    LearningModule,
    LearningProgress,
    RepetitionState,
    ReviewTask,
)
from deeptutor.learning.storage import LearningStore


def test_learner_model_store_and_compact_snapshot(tmp_path: Path) -> None:
    store = LearnerModelStore(tmp_path / "learner_model.sqlite3")
    # Empty store returns empty snapshot (zero prompt overhead)
    assert build_learner_model_snapshot(store) == ""

    store.upsert_proposition(
        topic_id="opamps",
        statement="Ideal op-amp draws zero input current.",
        status="verified",
        mastery_depth=0.92,
        cluster_slug="analog-opamps",
        source_capability="solve",
    )
    store.record_analogy(topic_id="opamps", analogy="Feedback acts like a thermostat")
    store.record_behavioral_evidence(
        capability="chat",
        topic_id="opamps",
        outcome="missed",
        note="Confused virtual short with physical wire",
        correction="Only valid under negative feedback in linear region",
    )

    snap = build_learner_model_snapshot(store)
    assert "[Runtime context: learner_model_snapshot]" in snap
    assert "Confused virtual short" in snap
    assert "thermostat" in snap
    assert len(snap) <= 900

    fastapi = pytest.importorskip("fastapi")
    testclient = pytest.importorskip("fastapi.testclient")
    app = fastapi.FastAPI()
    app.include_router(create_learner_model_router(store=store))
    client = testclient.TestClient(app)
    res = client.get("/api/pentagram/learner-model/snapshot")
    assert res.status_code == 200
    assert res.json()["data"]["propositions"]


def test_active_reading_cloze_occlusion_pack_and_promotion_gate(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("DEEPTUTOR_OBSIDIAN_LIVE", "off")
    cards = extract_cloze_cards(
        "By **Kirchhoff's Current Law**, the sum of currents entering a node is zero ($\\sum I = 0$).",
        source_id="sadiku-ch2",
        page_number=42,
    )
    assert len(cards) == 1
    assert "{{c1::Kirchhoff's Current Law}}" in cards[0]["front"]
    assert "\\(\\sum I = 0\\)" in cards[0]["front"]
    assert cards[0]["citation"] == "sadiku-ch2#p42:para1"
    assert cards[0]["deep_link"] == "deeptutor://note/sadiku-ch2"

    occ = build_image_occlusion_card(
        image_ref="E:/Books/fig2-4.png",
        source_id="sadiku-ch2",
        page_number=44,
        masks=[{"x": 0.1, "y": 0.2, "w": 0.3, "h": 0.15, "label": "Node A"}],
    )
    assert occ["kind"] == "image_occlusion"
    assert occ["masks"][0]["label"] == "Node A"

    assert build_gaussboard_deeplink("b1", obj_id="o2", page=3).startswith("gaussboard://open?")
    assert build_mermaid_manager_deeplink("Diagrams/kcl.mmd").startswith(
        "mermaid-manager://open?file="
    )

    hl_store = HighlightQueueStore(tmp_path / "hl.sqlite3")
    hl = hl_store.add_highlight(
        source_id="sadiku-ch2",
        excerpt="Current conservation holds at every lumped node.",
        page_number=42,
        cluster_slug="dc-circuits",
    )
    assert hl["citation"] == "sadiku-ch2#p42:para0"

    pack = export_cluster_pack(
        "dc-circuits",
        highlights=hl_store.list_highlights(cluster_slug="dc-circuits"),
        gaussboard_ids=["board-1"],
        diagram_paths=["Diagrams/kcl.mmd"],
    )
    validated = validate_cluster_pack(pack)
    assert validated["cluster_slug"] == "dc-circuits"
    assert len(validated["highlights"]) == 1

    # 3-question Active Promotion Gate
    fail_gate = evaluate_promotion_gate(["short", "too short", ""])
    assert fail_gate["passed"] is False

    vault_dir = tmp_path / "Zettelkasten"
    note_path = vault_dir / "DeepTutor" / "Staging" / "kcl-summary.md"
    note_path.parent.mkdir(parents=True)
    note_path.write_text(
        "---\ntitle: KCL\nstatus: unverified-ai-intake\ngraph_tier: staging\n---\n\nSummary.\n",
        encoding="utf-8",
    )
    refused = promote_staging_note("DeepTutor/Staging/kcl-summary.md", ["no"], vault_dir=vault_dir)
    assert refused["promoted"] is False

    promoted = promote_staging_note(
        "DeepTutor/Staging/kcl-summary.md",
        [
            "Charge cannot accumulate at a single circuit node over time.",
            "Assumes the lumped-element model where wavelengths exceed circuit size.",
            "Fails in high-frequency transmission lines with distributed capacitance.",
        ],
        vault_dir=vault_dir,
    )
    assert promoted["promoted"] is True
    assert promoted["transport"] == "disk_patched"
    after = note_path.read_text(encoding="utf-8")
    assert "graph_tier: personal_kg" in after
    assert "status: verified" in after

    fastapi = pytest.importorskip("fastapi")
    testclient = pytest.importorskip("fastapi.testclient")
    app = fastapi.FastAPI()
    app.include_router(
        create_active_reading_router(
            highlight_store=hl_store,
            snapshot_store=StudySnapshotStore(tmp_path / "snaps.sqlite3"),
            vault_dir=vault_dir,
        )
    )
    client = testclient.TestClient(app)
    resp = client.get("/api/pentagram/active-reading/deep-links?board_id=b9&diagram_path=a/b.mmd")
    assert resp.status_code == 200
    assert "gaussboard" in resp.json() and "mermaid_manager" in resp.json()


def test_study_queue_aggregates_frontier_due_stale_and_20min_plan(tmp_path: Path) -> None:
    now = time.time()
    ls = LearningStore(root=tmp_path / "learning")
    ls.save(
        LearningProgress(
            book_id="circuits-1",
            modules=[
                LearningModule(
                    id="m1",
                    name="Basics",
                    order=0,
                    knowledge_points=[
                        KnowledgePoint(
                            id="kp_ohm",
                            name="Ohm's Law",
                            type=KnowledgeType.PROCEDURE,
                            module_id="m1",
                        ),
                        KnowledgePoint(
                            id="kp_kcl",
                            name="KCL",
                            type=KnowledgeType.CONCEPT,
                            module_id="m1",
                            prerequisite_ids=["kp_ohm"],
                        ),
                    ],
                )
            ],
            mastery_levels={"kp_ohm": 0.95},
            review_queue=[
                ReviewTask(
                    id="t1",
                    knowledge_point_id="kp_ohm",
                    knowledge_type=KnowledgeType.PROCEDURE,
                    due_at=now - 3600,
                    priority=10,
                    state=RepetitionState(next_review_at=now - 3600),
                    forgetting_risk=0.9,
                    reason="anki_leech",
                )
            ],
        )
    )
    snaps = StudySnapshotStore(tmp_path / "snaps.sqlite3")
    snaps.ingest(
        {
            "xref_id": "xref_stale_b4",
            "cluster_slug": "ac-phasors",
            "title": "AC Phasors",
            "mastery_depth": 0.4,
            "last_studied_at": (datetime.now(timezone.utc) - timedelta(days=21)).isoformat(),
        }
    )

    queue = build_study_queue(learning_store=ls, snapshot_store=snaps, now=now)
    assert queue["leech_count"] == 1
    assert queue["stale_count"] == 1
    assert queue["frontier"]["knowledge_point_id"] == "kp_kcl"
    assert queue["session_plan"]["duration_minutes"] == 20
    assert len(queue["session_plan"]["blocks"]) >= 2

    fastapi = pytest.importorskip("fastapi")
    testclient = pytest.importorskip("fastapi.testclient")
    app = fastapi.FastAPI()
    app.include_router(create_study_queue_router(learning_store=ls, snapshot_store=snaps))
    client = testclient.TestClient(app)
    res = client.get("/api/pentagram/study-queue")
    assert res.status_code == 200
    assert res.json()["leech_count"] == 1
