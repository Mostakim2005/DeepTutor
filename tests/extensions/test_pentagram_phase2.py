"""Unit tests for the fork-isolated Pentagram Phase 2 bridges."""

from __future__ import annotations

import asyncio
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
from typing import Any

from deeptutor.extensions.pentagram.mcp_config import (
    build_pentagram_mcp_specs,
    merge_pentagram_mcp_servers,
)
from deeptutor.extensions.pentagram.obsidian_live import try_live_read, try_live_search
from deeptutor.extensions.pentagram.rag_manager import (
    RAG_MANAGER_KB_TYPE,
    RAG_MANAGER_PROVIDER,
    RagManagerClient,
    RagManagerConfig,
    RagManagerPipeline,
    _format_hit_content,
    config_from_entry,
)
from deeptutor.extensions.pentagram.registry import REGISTRY_ENV_VAR, SECRETS_ENV_VAR
from deeptutor.knowledge.kb_types import (
    CONNECTED_KB_TYPES,
    is_connected_kb,
    supports_rag_retrieval,
)
from deeptutor.services.rag.factory import (
    KNOWN_PROVIDERS,
    get_pipeline,
    normalize_provider_name,
)


def test_rag_manager_kb_type_and_factory_registration() -> None:
    assert RAG_MANAGER_KB_TYPE in CONNECTED_KB_TYPES
    entry = {"type": RAG_MANAGER_KB_TYPE, "rag_provider": RAG_MANAGER_PROVIDER}
    assert is_connected_kb(entry) is True
    assert supports_rag_retrieval(entry) is True
    assert RAG_MANAGER_PROVIDER in KNOWN_PROVIDERS
    assert normalize_provider_name(RAG_MANAGER_PROVIDER) == RAG_MANAGER_PROVIDER
    assert isinstance(get_pipeline(RAG_MANAGER_PROVIDER), RagManagerPipeline)


def test_rag_manager_pipeline_search_and_provenance(monkeypatch, tmp_path: Path) -> None:
    reg_file = tmp_path / "ecosystem-registry.json"
    sec_file = tmp_path / "ecosystem-secrets.json"
    reg_file.write_text(
        json.dumps(
            {
                "paths": {"secretsFile": str(sec_file)},
                "services": {"ragManager": {"url": "http://127.0.0.1:27130"}},
            }
        ),
        encoding="utf-8",
    )
    sec_file.write_text(
        json.dumps({"tokens": {"ragManager": "rag-tok-123"}}),
        encoding="utf-8",
    )
    monkeypatch.setenv(REGISTRY_ENV_VAR, str(reg_file))
    monkeypatch.delenv(SECRETS_ENV_VAR, raising=False)

    cfg = config_from_entry(
        {"collection": "nihon-vault", "cluster": "academic", "domain": "Physics"}
    )
    assert cfg.server_url == "http://127.0.0.1:27130"
    assert cfg.token == "rag-tok-123"
    assert cfg.collection == "nihon-vault"
    assert cfg.cluster == "academic"
    assert cfg.domain == "Physics"

    content, sources = _format_hit_content(
        [
            {
                "text": "Maxwell equations in differential form.",
                "xref_id": "obsidian:Nihon/EM.md#maxwell",
                "source": "Nihon/EM.md",
                "uri": "obsidian://open?vault=Nihon&file=EM",
                "collection": "nihon-vault",
                "cluster": "academic",
                "domain": "Physics",
                "score": 0.94,
            }
        ]
    )
    assert "obsidian:Nihon/EM.md#maxwell" in content
    assert sources[0]["xref_id"] == "obsidian:Nihon/EM.md#maxwell"
    assert sources[0]["uri"] == "obsidian://open?vault=Nihon&file=EM"
    assert sources[0]["cluster"] == "academic"
    assert sources[0]["domain"] == "Physics"

    class _FakeClient:
        def __init__(self, config: RagManagerConfig) -> None:
            self.config = config

        async def retrieve(
            self, query: str, *, mode: str = "hybrid", top_k: int = 8
        ) -> dict[str, Any]:
            assert self.config.token == "rag-tok-123"
            return {"content": content, "sources": sources}

    pipe = RagManagerPipeline(
        client_factory=_FakeClient,
        entry_loader=lambda _base, _kb: {"collection": "nihon-vault"},
    )
    res = asyncio.run(pipe.search("maxwell equations", "pentagram_kb"))
    assert res["provider"] == RAG_MANAGER_PROVIDER
    assert res["sources"][0]["xref_id"] == "obsidian:Nihon/EM.md#maxwell"
    assert asyncio.run(pipe.delete("pentagram_kb")) is True

    try:
        asyncio.run(pipe.initialize("pentagram_kb", ["a.pdf"]))
    except RuntimeError as exc:
        assert "RAG Manager" in str(exc)
    else:
        raise AssertionError("Expected RuntimeError from initialize()")


def test_obsidian_live_transport_and_fallback(monkeypatch, tmp_path: Path) -> None:
    seen_auth: list[str | None] = []

    class _ObsidianStub(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def do_POST(self) -> None:  # noqa: N802
            seen_auth.append(self.headers.get("Authorization"))
            body = json.dumps(
                [{"filename": "Physics/EM.md", "score": 1.0, "matches": [{"context": "Gauss law"}]}]
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            seen_auth.append(self.headers.get("Authorization"))
            body = b"# Live Note\nUnsaved buffer content"
            self.send_response(200)
            self.send_header("Content-Type", "text/markdown")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), _ObsidianStub)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        reg_file = tmp_path / "reg.json"
        sec_file = tmp_path / "sec.json"
        reg_file.write_text(
            json.dumps(
                {
                    "paths": {"secretsFile": str(sec_file)},
                    "services": {"obsidianAgentManager": {"url": f"http://127.0.0.1:{port}"}},
                }
            ),
            encoding="utf-8",
        )
        sec_file.write_text(
            json.dumps({"tokens": {"obsidianAgentManager": "obs-tok-9"}}),
            encoding="utf-8",
        )
        monkeypatch.setenv(REGISTRY_ENV_VAR, str(reg_file))
        monkeypatch.delenv(SECRETS_ENV_VAR, raising=False)

        hits = try_live_search("Gauss")
        assert hits is not None
        assert hits[0]["path"] == "Physics/EM.md"
        assert hits[0]["transport"] == "live"

        note = try_live_read("active")
        assert note is not None
        assert "Unsaved buffer content" in note["body"]
        assert note["transport"] == "live"
        assert seen_auth == ["Bearer obs-tok-9", "Bearer obs-tok-9"]
    finally:
        server.shutdown()
        server.server_close()

    # Once server is closed, both helpers degrade cleanly to None (disk fallback)
    assert try_live_search("Gauss", timeout_s=0.3) is None
    assert try_live_read("active", timeout_s=0.3) is None


def test_pentagram_mcp_injection_and_user_precedence(monkeypatch, tmp_path: Path) -> None:
    reg_file = tmp_path / "reg.json"
    sec_file = tmp_path / "sec.json"
    reg_file.write_text(
        json.dumps(
            {
                "paths": {"secretsFile": str(sec_file)},
                "services": {
                    "ragManager": {"mcp": "http://127.0.0.1:27130/mcp"},
                    "obsidianAgentManager": {"mcp": "http://127.0.0.1:27125/mcp"},
                },
            }
        ),
        encoding="utf-8",
    )
    sec_file.write_text(
        json.dumps(
            {
                "tokens": {
                    "ragManager": "rag-mcp-tok",
                    "obsidianAgentManager": "obs-mcp-tok",
                }
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv(REGISTRY_ENV_VAR, str(reg_file))
    monkeypatch.delenv(SECRETS_ENV_VAR, raising=False)

    specs = build_pentagram_mcp_specs()
    assert specs["rag-manager"]["url"] == "http://127.0.0.1:27130/mcp"
    assert specs["rag-manager"]["headers"]["Authorization"] == "Bearer rag-mcp-tok"
    assert specs["rag-manager"]["allow_private_network"] is True
    assert specs["obsidian-agent-manager"]["url"] == "http://127.0.0.1:27125/mcp"

    class _FakeServerConfig:
        def __init__(self, data: dict[str, Any]) -> None:
            self.data = data

        @classmethod
        def model_validate(cls, data: dict[str, Any]) -> _FakeServerConfig:
            return cls(data)

    class _FakeConfig:
        def __init__(self, servers: dict[str, Any]) -> None:
            self.servers = servers

    user_override = _FakeServerConfig({"url": "http://127.0.0.1:9999/mcp", "enabled": False})
    merged = merge_pentagram_mcp_servers(
        _FakeConfig({"rag-manager": user_override}),
        server_config_cls=_FakeServerConfig,
    )
    # Existing user entry is preserved; missing peer is injected
    assert merged.servers["rag-manager"] is user_override
    assert merged.servers["obsidian-agent-manager"].data["url"] == "http://127.0.0.1:27125/mcp"


def test_rag_manager_client_http_roundtrip() -> None:
    seen_payloads: list[dict[str, Any]] = []

    class _RagStub(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            seen_payloads.append(payload)
            body = json.dumps(
                {
                    "results": [
                        {
                            "text": f"Match for {payload['query']}",
                            "xref_id": "rag:doc-1#c1",
                            "source": "doc-1.md",
                            "cluster": payload.get("cluster", "academic"),
                            "domain": payload.get("domain", "Mathematics"),
                        }
                    ]
                }
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), _RagStub)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        client = RagManagerClient(RagManagerConfig(server_url=f"http://127.0.0.1:{port}"))
        result = asyncio.run(
            client.retrieve("eigenvalues", cluster="academic", domain="Mathematics")
        )
        assert "Match for eigenvalues" in result["content"]
        assert result["sources"][0]["xref_id"] == "rag:doc-1#c1"
        assert result["sources"][0]["cluster"] == "academic"
        assert result["sources"][0]["domain"] == "Mathematics"
        assert seen_payloads[-1]["cluster"] == "academic"
        assert seen_payloads[-1]["domain"] == "Mathematics"
    finally:
        server.shutdown()
        server.server_close()
