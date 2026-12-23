"""Phase B tests: YouTube queue receiver, loopback Bearer auth, Whisper fallback, and batch idempotency."""

from __future__ import annotations

import asyncio
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
from types import SimpleNamespace
from typing import Any

from deeptutor.extensions.pentagram.auth import install_pentagram_auth
from deeptutor.extensions.transformations.store import TransformationStore
from deeptutor.extensions.youtube_queue import (
    ExtractedVideoTranscript,
    YouTubeQueueLedger,
    create_youtube_queue_router,
    extract_youtube_transcript,
    ingest_youtube_url,
)


def test_extractor_captioned_and_whisper_fallback() -> None:
    async def no_cc(_url: str) -> None:
        return None

    async def captioned(_url: str, _lang: str) -> Any:
        return SimpleNamespace(
            metadata={
                "title": "Linear Algebra Lecture",
                "chapters": [{"title": "Intro", "start": 0}],
            },
            cues=[{"start": 15, "text": "Vectors span spaces."}],
        )

    res = asyncio.run(
        extract_youtube_transcript(
            "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            content_core_func=no_cc,
            video_learning_func=captioned,
        )
    )
    assert res.method == "video_learning"
    assert res.video_id == "dQw4w9WgXcQ"
    assert "(?t=15)" in res.transcript
    assert res.title == "Linear Algebra Lecture"

    # Now simulate no captions -> RAG Manager Groq Whisper HTTP fallback
    class WhisperStub(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            assert payload["video_id"] == "dQw4w9WgXcQ"
            assert self.headers.get("Authorization") == "Bearer rag-tok"
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(
                json.dumps({"transcript": "Whisper transcribed audio."}).encode("utf-8")
            )

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), WhisperStub)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:

        async def empty_captions(_url: str, _lang: str) -> Any:
            return SimpleNamespace(metadata={}, cues=[])

        fallback = asyncio.run(
            extract_youtube_transcript(
                "https://youtu.be/dQw4w9WgXcQ",
                rag_url=f"http://127.0.0.1:{server.server_port}",
                rag_token="rag-tok",
                content_core_func=no_cc,
                video_learning_func=empty_captions,
            )
        )
    finally:
        server.shutdown()
        server.server_close()

    assert fallback.method == "rag_whisper"
    assert fallback.transcript == "Whisper transcribed audio."


def test_ingest_idempotency_by_video_id(tmp_path: Path) -> None:
    calls = {"extract": 0, "complete": 0, "export": 0}

    async def fake_extract(url: str, _lang: str) -> ExtractedVideoTranscript:
        calls["extract"] += 1
        return ExtractedVideoTranscript(
            video_id="abc123DEF45",
            canonical_url=url,
            title="Test Video",
            transcript="[00:10](?t=10) Important point",
            method="video_learning",
        )

    async def fake_complete(_prompt: str, _sys: str) -> str:
        calls["complete"] += 1
        return "Verdict: WATCH\n- [00:10](?t=10) Important point"

    async def fake_export(insight: dict[str, Any]) -> dict[str, Any]:
        calls["export"] += 1
        return {
            "obsidian_uri": f"obsidian://open?vault=Nihon&file={insight['id']}.md",
            "rag_ingested": True,
        }

    async def scenario() -> None:
        db = tmp_path / "transformations.db"
        store = TransformationStore(db)
        ledger = YouTubeQueueLedger(db)

        first = await ingest_youtube_url(
            url="https://www.youtube.com/watch?v=abc123DEF45",
            store=store,
            ledger=ledger,
            extractor_func=fake_extract,
            complete_func=fake_complete,
            export_func=fake_export,
        )
        second = await ingest_youtube_url(
            url="https://youtu.be/abc123DEF45?t=42",
            store=store,
            ledger=ledger,
            extractor_func=fake_extract,
            complete_func=fake_complete,
            export_func=fake_export,
        )
        assert first["status"] == "ingested"
        assert second["status"] == "already_ingested"
        assert second["insight_id"] == first["insight_id"]
        assert calls == {"extract": 1, "complete": 1, "export": 1}

    asyncio.run(scenario())


def test_youtube_queue_loopback_bearer_auth_http(tmp_path: Path, monkeypatch: Any) -> None:
    import pytest

    fastapi = pytest.importorskip("fastapi")
    testclient = pytest.importorskip("fastapi.testclient")

    secrets_file = tmp_path / "secrets.json"
    secrets_file.write_text(
        json.dumps({"tokens": {"deepTutor": "dt-secret-token"}}), encoding="utf-8"
    )
    monkeypatch.setenv("PENTAGRAM_SECRETS_FILE", str(secrets_file))
    monkeypatch.setenv("DEEPTUTOR_PENTAGRAM_AUTH", "scoped")

    async def fake_extract(url: str, _lang: str) -> ExtractedVideoTranscript:
        return ExtractedVideoTranscript(
            video_id="xyz987UVW12",
            canonical_url=url,
            title="Clip",
            transcript="Clip text",
            method="video_learning",
        )

    async def fake_complete(_prompt: str, _sys: str) -> str:
        return "Verdict: SKIM"

    async def fake_export(_insight: dict[str, Any]) -> dict[str, Any]:
        return {"obsidian_uri": "obsidian://open?vault=Nihon&file=clip.md", "rag_ingested": True}

    store = TransformationStore(tmp_path / "transformations.db")
    ledger = YouTubeQueueLedger(tmp_path / "transformations.db")
    app = fastapi.FastAPI()
    install_pentagram_auth(app)
    app.include_router(
        create_youtube_queue_router(
            store=store,
            ledger=ledger,
            extractor_func=fake_extract,
            complete_func=fake_complete,
            export_func=fake_export,
        )
    )
    client = testclient.TestClient(app)

    unauth = client.post(
        "/api/pentagram/youtube/ingest", json={"url": "https://youtu.be/xyz987UVW12"}
    )
    assert unauth.status_code == 401

    ok = client.post(
        "/api/pentagram/youtube/queue",
        headers={"Authorization": "Bearer dt-secret-token"},
        json={
            "urls": ["https://youtu.be/xyz987UVW12", "https://www.youtube.com/watch?v=xyz987UVW12"]
        },
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["count"] == 2
    assert body["results"][0]["status"] == "ingested"
    assert body["results"][1]["status"] == "already_ingested"
