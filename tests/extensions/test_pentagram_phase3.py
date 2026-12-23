"""Unit tests for the fork-isolated Pentagram Phase 3 modules."""

from __future__ import annotations

from dataclasses import dataclass
from io import StringIO
import json
from pathlib import Path
import socket
import sys

from deeptutor.extensions.pentagram.cli_discovery import (
    discover_system_cli_binary,
    list_discovered_cli_anything_binaries,
)
from deeptutor.extensions.pentagram.cli_output import (
    EXIT_OK,
    EXIT_UNREACHABLE,
    EXIT_VALIDATION_ERROR,
    emit_cli_result,
    resolve_output_format,
)
from deeptutor.extensions.pentagram.doctor_peers import (
    build_pentagram_doctor_checks,
    probe_pentagram_peers,
)
from deeptutor.extensions.pentagram.providers import (
    build_cliproxyapi_provider_spec,
    get_cliproxyapi_base_url,
    normalize_ollama_url,
)
from deeptutor.extensions.pentagram.registry import REGISTRY_ENV_VAR
from deeptutor.services.config.embedding_endpoint import EMBEDDING_PROVIDER_DEFAULT_ENDPOINTS


def test_cliproxyapi_preset_and_ollama_normalization(monkeypatch, tmp_path: Path) -> None:
    reg = tmp_path / "reg.json"
    reg.write_text(
        json.dumps(
            {
                "services": {
                    "cliProxyApi": {"openaiBase": "http://127.0.0.1:8317/v1/"},
                    "ollama": {"url": "http://127.0.0.1:11434"},
                }
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv(REGISTRY_ENV_VAR, str(reg))

    assert get_cliproxyapi_base_url() == "http://127.0.0.1:8317/v1"
    assert (
        normalize_ollama_url("http://localhost:11434/api/embed")
        == "http://127.0.0.1:11434/api/embed"
    )
    assert normalize_ollama_url(default_path="/api/embed") == "http://127.0.0.1:11434/api/embed"
    assert "11434/api/embed" in EMBEDDING_PROVIDER_DEFAULT_ENDPOINTS["ollama"]

    @dataclass(frozen=True)
    class _FakeSpec:
        name: str
        keywords: tuple[str, ...]
        env_key: str
        display_name: str
        is_gateway: bool
        is_local: bool
        detect_by_base_keyword: str
        default_api_base: str

    spec = build_cliproxyapi_provider_spec(_FakeSpec)
    assert spec.name == "cliproxyapi"
    assert spec.is_gateway is True
    assert spec.is_local is True
    assert spec.default_api_base == "http://127.0.0.1:8317/v1"


def test_cli_discovery_from_registry_local_bin(monkeypatch, tmp_path: Path) -> None:
    local_bin = tmp_path / "bin"
    local_bin.mkdir()
    suffix = ".exe" if sys.platform == "win32" else ""
    fake_bin = local_bin / f"cli-anything-obsidian{suffix}"
    fake_bin.write_text("stub", encoding="utf-8")

    reg = tmp_path / "reg.json"
    reg.write_text(
        json.dumps({"paths": {"localBin": str(local_bin)}}),
        encoding="utf-8",
    )
    monkeypatch.setenv(REGISTRY_ENV_VAR, str(reg))

    found = discover_system_cli_binary(["cli-anything-obsidian"])
    assert found == fake_bin

    discovered = list_discovered_cli_anything_binaries()
    assert len(discovered) == 1
    assert discovered[0]["name"] == "cli-anything-obsidian"


def test_cli_output_json_envelope_and_exit_codes() -> None:
    assert resolve_output_format("text", json_flag=True) == "json"
    assert resolve_output_format("json", json_flag=False) == "json"
    assert resolve_output_format("text", json_flag=False) == "text"

    buf = StringIO()
    code = emit_cli_result(
        {"peers": 6},
        fmt="json",
        ok=True,
        exit_code=EXIT_OK,
        stream=buf,
    )
    assert code == 0
    parsed = json.loads(buf.getvalue())
    assert parsed == {"ok": True, "exit_code": 0, "data": {"peers": 6}, "error": None}

    err_buf = StringIO()
    err_code = emit_cli_result(
        None,
        json_flag=True,
        ok=False,
        error="Peer unreachable",
        exit_code=EXIT_UNREACHABLE,
        stream=err_buf,
    )
    assert err_code == 3
    assert EXIT_VALIDATION_ERROR == 2
    assert json.loads(err_buf.getvalue())["error"] == "Peer unreachable"


def test_doctor_pentagram_peer_probes_non_destructive(monkeypatch, tmp_path: Path) -> None:
    # Bind one temporary loopback listener to verify pass vs skip (WARN)
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    sock.listen(8)
    open_port = sock.getsockname()[1]

    closed_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    closed_sock.bind(("127.0.0.1", 0))
    closed_port = closed_sock.getsockname()[1]
    closed_sock.close()

    try:
        reg = tmp_path / "reg.json"
        reg.write_text(
            json.dumps(
                {
                    "services": {
                        "ragManager": {"url": f"http://127.0.0.1:{open_port}"},
                        "obsidianAgentManager": {"url": f"http://127.0.0.1:{closed_port}"},
                        "cliProxyApi": {"url": f"http://127.0.0.1:{closed_port}"},
                        "ollama": {"url": f"http://127.0.0.1:{closed_port}"},
                        "ankiConnect": {"url": f"http://127.0.0.1:{closed_port}"},
                        "ankiPentagramBridge": {"url": f"http://127.0.0.1:{closed_port}"},
                        "paradeeTts": {"url": f"http://127.0.0.1:{closed_port}"},
                    }
                }
            ),
            encoding="utf-8",
        )
        monkeypatch.setenv(REGISTRY_ENV_VAR, str(reg))

        probed = {p["service"]: p for p in probe_pentagram_peers(timeout_s=0.2)}
        assert probed["ragManager"]["reachable"] is True
        assert probed["obsidianAgentManager"]["reachable"] is False

        @dataclass(frozen=True)
        class _Check:
            key: str
            label: str
            status: str
            detail: str
            required: bool = True

        checks = build_pentagram_doctor_checks(_Check, timeout_s=0.2)
        assert len(checks) == 7
        by_key = {c.key: c for c in checks}
        assert by_key["pentagram_ragManager"].status == "pass"
        assert by_key["pentagram_ragManager"].required is False
        assert by_key["pentagram_obsidianAgentManager"].status == "skip"
        assert by_key["pentagram_obsidianAgentManager"].required is False
        assert "WARN:" in by_key["pentagram_obsidianAgentManager"].detail
    finally:
        sock.close()
