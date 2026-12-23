"""Unit tests for the fork-isolated Pentagram Phase 4 modules (FSRS + Anki proxy)."""

from __future__ import annotations

import asyncio
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
from typing import Any

from deeptutor.extensions.pentagram.anki_proxy import (
    AnkiConnectClient,
    build_deeptutor_backlink,
    build_xref_id,
    export_practice_engine_bank,
    normalize_anki_mathjax,
)
from deeptutor.extensions.pentagram.fsrs_scheduler import replay_review_events
from deeptutor.services.practice.scheduler import DAY, schedule


def test_fsrs_schedule_and_replay_invariants() -> None:
    now = 1_700_000_000.0
    first_good = schedule({}, "good", now)
    second_good = schedule(first_good, "good", now + first_good["interval_days"] * DAY)
    assert first_good["interval_days"] < second_good["interval_days"]
    assert first_good["fsrs_stability"] > 0
    assert 1.0 <= first_good["fsrs_difficulty"] <= 10.0

    again = schedule(second_good, "again", now + 10 * DAY)
    assert 0 < again["interval_days"] < 1
    assert again["lapses"] == 1
    assert again["streak"] == 0

    hard = schedule({}, "hard", now)
    assert (
        schedule(hard, "good", now + DAY)["interval_days"]
        >= schedule(hard, "hard", now + DAY)["interval_days"]
    )

    replayed = replay_review_events(
        [
            {"rating": "good", "reviewed_at": now + 3 * DAY},
            {"rating": "good", "reviewed_at": now},
        ]
    )
    assert replayed["review_count"] == 2
    assert replayed["streak"] == 2
    assert replayed["interval_days"] > first_good["interval_days"]


def test_mathjax_normalization_and_practice_bank_export() -> None:
    src = "Inline $E=mc^2$ and display $$\\int_0^1 x^2 dx$$"
    converted = normalize_anki_mathjax(src)
    assert converted == "Inline \\(E=mc^2\\) and display \\[\\int_0^1 x^2 dx\\]"
    # Idempotent on already-normalized MathJax
    assert normalize_anki_mathjax(converted) == converted

    xref = build_xref_id("quiz", "q-101", 1, "What is Gauss's law?")
    assert xref == "deeptutor:quiz:q-101#c1"
    assert build_deeptutor_backlink("quiz", "q-101") == "deeptutor://quiz/q-101"
    assert build_deeptutor_backlink("note", "em-01") == "deeptutor://note/em-01"

    bank = export_practice_engine_bank(
        [{"front": "Define $F=ma$", "back": "Newton's 2nd law"}],
        deck_name="Physics",
        source_kind="quiz",
        source_id="q-101",
    )
    assert bank["schemaVersion"] == 1
    assert bank["count"] == 1
    assert bank["cards"][0]["xref_id"] == "deeptutor:quiz:q-101#c1"
    assert bank["cards"][0]["deep_link"] == "deeptutor://quiz/q-101"
    assert "\\(F=ma\\)" in bank["cards"][0]["front"]


def test_anki_connect_proxy_http_roundtrip_and_offline_fallback() -> None:
    seen_actions: list[str] = []
    seen_notes: list[dict[str, Any]] = []

    class _AnkiStub(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length", "0"))
            req = json.loads(self.rfile.read(length).decode("utf-8"))
            action = req["action"]
            seen_actions.append(action)
            if action == "version":
                result: Any = 6
            elif action == "createDeck":
                result = 1001
            elif action == "addNotes":
                notes = req["params"]["notes"]
                seen_notes.extend(notes)
                result = [5001 + i for i in range(len(notes))]
            else:
                result = None
            body = json.dumps({"result": result, "error": None}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), _AnkiStub)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        client = AnkiConnectClient(f"http://127.0.0.1:{port}", timeout_s=2.0)
        st = asyncio.run(client.status())
        assert st["reachable"] is True
        assert st["version"] == 6

        res = asyncio.run(
            client.push_cards(
                deck_name="DeepTutor::Physics",
                source_kind="quiz",
                source_id="q-42",
                cards=[{"front": "State $\\nabla \\cdot E$", "back": "$\\rho / \\varepsilon_0$"}],
            )
        )
        assert res["pushed"] == 1
        assert res["duplicates"] == 0
        assert seen_actions == ["version", "createDeck", "addNotes"]
        assert "\\(\\nabla \\cdot E\\)" in seen_notes[0]["fields"]["Front"]
        assert "deeptutor://quiz/q-42" in seen_notes[0]["fields"]["Back"]
        assert "xref::deeptutor:quiz:q-42#c1" in seen_notes[0]["tags"]
    finally:
        server.shutdown()
        server.server_close()

    # Once AnkiConnect is closed, status degrades cleanly and push returns offline TSV fallback
    offline_status = asyncio.run(
        AnkiConnectClient(f"http://127.0.0.1:{port}", timeout_s=0.3).status()
    )
    assert offline_status["reachable"] is False

    offline_push = asyncio.run(
        AnkiConnectClient(f"http://127.0.0.1:{port}", timeout_s=0.3).push_cards(
            deck_name="DeepTutor::Physics",
            source_kind="quiz",
            source_id="q-42",
            cards=[{"front": "Q1", "back": "A1"}],
        )
    )
    assert offline_push["pushed"] == 0
    assert "#separator:tab" in offline_push["offline_tsv"]
    assert "deeptutor://quiz/q-42" in offline_push["offline_tsv"]


def test_anki_lapse_pullback_and_bridge_flush(tmp_path) -> None:
    from deeptutor.extensions.pentagram.anki_proxy import (
        AnkiPentagramBridgeClient,
        sync_anki_lapses,
    )
    from deeptutor.learning.models import (
        KnowledgePoint,
        KnowledgeType,
        LearningModule,
        LearningProgress,
    )
    from deeptutor.learning.storage import LearningStore

    bridge_calls: list[str] = []

    class _BridgeStub(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def do_GET(self) -> None:  # noqa: N802
            bridge_calls.append(f"GET {self.path}")
            body = json.dumps({"ok": True, "service": "anki-pentagram-bridge"}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self) -> None:  # noqa: N802
            bridge_calls.append(f"POST {self.path}")
            body = json.dumps({"ok": True, "flushed": 2}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    class _AnkiLapseStub(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length", "0"))
            req = json.loads(self.rfile.read(length).decode("utf-8"))
            action = req["action"]
            if action == "findNotes":
                result: Any = [901, 902]
            elif action == "notesInfo":
                result = [
                    {
                        "noteId": 901,
                        "tags": ["deeptutor", "xref::deeptutor:kp:kcl_node#c1", "leech"],
                        "cards": [701],
                        "fields": {"PE_Meta": {"value": ""}},
                    },
                    {
                        "noteId": 902,
                        "tags": ["deeptutor", "xref::deeptutor:kp:ohms_law#c1"],
                        "cards": [702],
                        "fields": {"PE_Meta": {"value": ""}},
                    },
                ]
            elif action == "cardsInfo":
                result = [
                    {"cardId": 701, "lapses": 4, "reps": 10, "deckName": "EE::Circuits"},
                    {"cardId": 702, "lapses": 0, "reps": 5, "deckName": "EE::Circuits"},
                ]
            else:
                result = None
            body = json.dumps({"result": result, "error": None}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    bridge_srv = ThreadingHTTPServer(("127.0.0.1", 0), _BridgeStub)
    anki_srv = ThreadingHTTPServer(("127.0.0.1", 0), _AnkiLapseStub)
    threading.Thread(target=bridge_srv.serve_forever, daemon=True).start()
    threading.Thread(target=anki_srv.serve_forever, daemon=True).start()

    try:
        store = LearningStore(root=tmp_path / "learning")
        store.save(
            LearningProgress(
                book_id="circuits-101",
                modules=[
                    LearningModule(
                        id="m1",
                        name="DC Circuits",
                        order=1,
                        knowledge_points=[
                            KnowledgePoint(
                                id="kcl_node",
                                name="KCL",
                                type=KnowledgeType.CONCEPT,
                                module_id="m1",
                            )
                        ],
                    )
                ],
            )
        )

        bridge = AnkiPentagramBridgeClient(
            f"http://127.0.0.1:{bridge_srv.server_port}", token="tok"
        )
        anki = AnkiConnectClient(f"http://127.0.0.1:{anki_srv.server_port}")
        res = asyncio.run(
            sync_anki_lapses(
                anki_client=anki,
                bridge_client=bridge,
                learning_store=store,
                path_id="circuits-101",
            )
        )
        assert res["bridge_flushed"] is True
        assert res["lapsed_count"] == 1
        assert res["evidence_added"] == 1
        assert res["gap_concepts"] == ["kcl_node"]
        assert "POST /v1/queue/flush" in bridge_calls

        # Idempotent on repeated sync
        res2 = asyncio.run(
            sync_anki_lapses(
                anki_client=anki,
                bridge_client=bridge,
                learning_store=store,
                path_id="circuits-101",
            )
        )
        assert res2["evidence_added"] == 0

        loaded = store.load("circuits-101")
        assert loaded is not None
        assert any(
            ev.source == "anki_lapse" and ev.knowledge_point_id == "kcl_node"
            for ev in loaded.learning_evidence
        )
        assert any(t.reason == "anki_leech" for t in loaded.review_queue)
        assert loaded.stage_failure_notes["kcl_node"].startswith("gap:anki_leech:")
    finally:
        bridge_srv.shutdown()
        bridge_srv.server_close()
        anki_srv.shutdown()
        anki_srv.server_close()
