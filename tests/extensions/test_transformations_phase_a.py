"""Phase A tests: Transformations SQLite CRUD, Jinja execution, 3-state context bridge, Obsidian/RAG export, and HTTP router."""

from __future__ import annotations

import asyncio
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
from typing import Any

from deeptutor.core.context import UnifiedContext
from deeptutor.extensions.transformations import (
    TransformationStore,
    create_transformations_router,
    export_insight_to_obsidian_and_rag_sync,
    inject_notebook_sources_into_context,
    render_transformation_prompt,
    run_transformation,
)


def test_store_seeds_defaults_and_crud_roundtrip(tmp_path: Path) -> None:
    async def scenario() -> None:
        store = TransformationStore(tmp_path / "transformations.db")
        items = await store.list_transformations()
        names = {item["name"] for item in items}
        assert {
            "dense_summary",
            "key_insights",
            "paper_analysis",
            "reflection_questions",
            "youtube_watch_or_skip",
        }.issubset(names)

        created = await store.create_transformation(
            name="custom_quiz",
            title="Custom Quiz",
            description="Quick quiz",
            prompt="Generate 3 MCQs.",
        )
        assert created["name"] == "custom_quiz"

        updated = await store.update_transformation(
            created["id"],
            title="Updated Quiz",
            apply_default=True,
        )
        assert updated is not None
        assert updated["title"] == "Updated Quiz"
        assert updated["apply_default"] is True

        assert await store.delete_transformation(created["id"]) is True
        assert await store.get_transformation(created["id"]) is None

    asyncio.run(scenario())


def test_runner_renders_zone3_jinja_and_persists_insight(tmp_path: Path) -> None:
    rendered = render_transformation_prompt("Summarize concisely.")
    assert "Summarize concisely." in rendered
    assert "# INPUT" in rendered

    async def fake_complete(prompt: str, system_prompt: str) -> str:
        assert "Watch-or-Skip" in system_prompt or "?t=" in system_prompt
        assert "lecture transcript" in prompt
        return "Verdict: WATCH IN FULL\n- [01:30](?t=90) Key proof"

    async def scenario() -> None:
        store = TransformationStore(tmp_path / "transformations.db")
        card = await run_transformation(
            store=store,
            source_id="yt-abc123",
            input_text="Full lecture transcript text.",
            transformation_name="youtube_watch_or_skip",
            title="Lecture 1",
            url="https://youtu.be/abc123",
            complete_func=fake_complete,
        )
        assert card["source_id"] == "yt-abc123"
        assert "?t=90" in card["content"]
        listed = await store.list_insights_for_source("yt-abc123")
        assert len(listed) == 1
        assert listed[0]["id"] == card["id"]

    asyncio.run(scenario())


def test_context_bridge_respects_3_state_budget() -> None:
    ctx = UnifiedContext(
        session_id="s-notebook",
        user_message="Explain key takeaways",
        notebook_source_context=[
            {
                "source_id": "s_off",
                "title": "Off Source",
                "mode": "off",
                "full_text": "HIDDEN_OFF_TEXT",
            },
            {
                "source_id": "s_sum",
                "title": "Summary Source",
                "mode": "insights",
                "summary_text": "Concise insight card.",
            },
            {
                "source_id": "s_full",
                "title": "Full Source",
                "mode": "full",
                "summary_text": "Fallback summary.",
                "full_text": "Z" * 2000,
            },
        ],
    )
    assembled = inject_notebook_sources_into_context(ctx, max_tokens=120)
    assert assembled is not None
    assert "HIDDEN_OFF_TEXT" not in ctx.source_manifest
    assert "Concise insight card." in ctx.source_manifest
    assert "Fallback summary." in ctx.source_manifest
    assert ctx.metadata["notebook_source_assembly"]["downgraded_to_summary"] == ["s_full"]


def test_export_bridge_writes_obsidian_disk_fallback_and_posts_rag(
    tmp_path: Path, monkeypatch: Any
) -> None:
    monkeypatch.setenv("DEEPTUTOR_OBSIDIAN_LIVE", "off")
    vault_dir = tmp_path / "Nihon"
    vault_dir.mkdir()

    received: list[dict[str, Any]] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length).decode("utf-8"))
            received.append(
                {"path": self.path, "body": body, "auth": self.headers.get("Authorization")}
            )
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"ok": true}')

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        rag_url = f"http://127.0.0.1:{server.server_port}"
        res = export_insight_to_obsidian_and_rag_sync(
            {
                "id": "ins-1",
                "source_id": "yt-1",
                "transformation_id": "builtin-youtube-watch-or-skip",
                "title": "Video Triage",
                "content": "Verdict: WATCH",
                "url": "https://youtu.be/dQw4w9WgXcQ",
            },
            vault_dir=vault_dir,
            rag_url=rag_url,
            rag_token="secret-rag-token",
        )
    finally:
        server.shutdown()
        server.server_close()

    assert res["obsidian_transport"] == "disk"
    assert res["vault_name"] == "Zettelkasten"
    assert res["rel_path"].startswith("DeepTutor/Staging/")
    assert res["status"] == "unverified-ai-intake"
    assert res["graph_tier"] == "staging"
    assert res["note_path"] is not None
    note_text = Path(res["note_path"]).read_text(encoding="utf-8")
    assert "xref_id: deeptutor:insight:yt-1:ins-1" in note_text
    assert "source_app: deeptutor" in note_text
    assert "graph_tier: staging" in note_text
    assert "status: unverified-ai-intake" in note_text
    assert "vault=Zettelkasten" in res["obsidian_uri"]
    assert res["rag_ingested"] is True
    assert received[0]["path"] == "/v1/ingest/event"
    assert received[0]["auth"] == "Bearer secret-rag-token"
    assert received[0]["body"]["xref_id"] == "deeptutor:insight:yt-1:ins-1"
    assert received[0]["body"]["graph_tier"] == "staging"


def test_export_bridge_protects_promoted_human_notes(tmp_path: Path, monkeypatch: Any) -> None:
    monkeypatch.setenv("DEEPTUTOR_OBSIDIAN_LIVE", "off")
    vault_dir = tmp_path / "Zettelkasten"
    staging_dir = vault_dir / "DeepTutor" / "Staging"
    staging_dir.mkdir(parents=True)
    target = staging_dir / "yt-9-ins-9.md"
    target.write_text(
        "---\ntitle: Human Note\nstatus: verified\ngraph_tier: personal_kg\n---\n\nMy verified prose.\n",
        encoding="utf-8",
    )
    res = export_insight_to_obsidian_and_rag_sync(
        {
            "id": "ins-9",
            "source_id": "yt-9",
            "title": "AI Overwrite Attempt",
            "content": "Should NOT replace human body.",
        },
        vault_dir=vault_dir,
        rag_url="http://127.0.0.1:9",
    )
    assert res["obsidian_transport"] == "disk_patched"
    after = target.read_text(encoding="utf-8")
    assert "My verified prose." in after
    assert "Should NOT replace human body." not in after
    assert "xref_id: deeptutor:insight:yt-9:ins-9" in after


def test_router_crud_and_insights_http(tmp_path: Path) -> None:
    import pytest

    fastapi = pytest.importorskip("fastapi")
    testclient = pytest.importorskip("fastapi.testclient")

    store = TransformationStore(tmp_path / "transformations.db")
    app = fastapi.FastAPI()
    app.include_router(create_transformations_router(store=store))
    client = testclient.TestClient(app)

    listing = client.get("/api/pentagram/transformations")
    assert listing.status_code == 200
    assert len(listing.json()) >= 5

    created = client.post(
        "/api/pentagram/transformations",
        json={"name": "flash_summary", "title": "Flash Summary", "prompt": "Be brief."},
    )
    assert created.status_code == 201
    tid = created.json()["id"]

    updated = client.put(f"/api/pentagram/transformations/{tid}", json={"title": "Quick Summary"})
    assert updated.status_code == 200
    assert updated.json()["title"] == "Quick Summary"

    deleted = client.delete(f"/api/pentagram/transformations/{tid}")
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True
