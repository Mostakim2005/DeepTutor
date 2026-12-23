"""Unit tests for the fork-isolated Pentagram Phase 1 extension."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from deeptutor.extensions.pentagram.auth import (
    PentagramBearerMiddleware,
    install_pentagram_auth,
    verify_pentagram_bearer,
)
from deeptutor.extensions.pentagram.network import (
    DEFAULT_LOOPBACK_HOST,
    LAN_BIND_HOST,
    resolve_bind_host,
    resolve_runner_host,
)
from deeptutor.extensions.pentagram.registry import (
    REGISTRY_ENV_VAR,
    SECRETS_ENV_VAR,
    get_app_entry,
    get_pentagram_token,
    get_service_url,
    load_ecosystem_registry,
    resolve_paradee_dir,
)
from deeptutor.services.voice.adapters import paradee as paradee_mod


def test_resolve_bind_host_defaults_to_loopback(monkeypatch) -> None:
    monkeypatch.delenv("DEEPTUTOR_BIND_HOST", raising=False)
    monkeypatch.delenv("DEEPTUTOR_ALLOW_LAN", raising=False)
    assert resolve_bind_host() == DEFAULT_LOOPBACK_HOST
    assert resolve_bind_host(allow_lan=True) == LAN_BIND_HOST
    assert resolve_bind_host("127.0.0.2") == "127.0.0.2"


def test_resolve_bind_host_respects_env_overrides(monkeypatch) -> None:
    monkeypatch.delenv("DEEPTUTOR_BIND_HOST", raising=False)
    monkeypatch.setenv("DEEPTUTOR_ALLOW_LAN", "true")
    assert resolve_bind_host() == LAN_BIND_HOST

    monkeypatch.setenv("DEEPTUTOR_BIND_HOST", "127.0.0.9")
    assert resolve_bind_host() == "127.0.0.9"


def test_resolve_runner_host_defaults_to_loopback(monkeypatch) -> None:
    monkeypatch.delenv("RUNNER_HOST", raising=False)
    monkeypatch.delenv("DEEPTUTOR_ALLOW_LAN", raising=False)
    assert resolve_runner_host() == DEFAULT_LOOPBACK_HOST

    monkeypatch.setenv("RUNNER_HOST", "0.0.0.0")
    assert resolve_runner_host() == "0.0.0.0"


def test_registry_and_secrets_load_and_fallback(monkeypatch, tmp_path: Path) -> None:
    reg_file = tmp_path / "ecosystem-registry.json"
    sec_file = tmp_path / "ecosystem-secrets.json"
    paradee_dir = tmp_path / "paradee-tts"
    paradee_dir.mkdir()

    reg_file.write_text(
        json.dumps(
            {
                "schemaVersion": 2,
                "paths": {"secretsFile": str(sec_file)},
                "apps": {"ragManager": {"url": "http://127.0.0.1:27130"}},
                "services": {
                    "ragManager": {"url": "http://127.0.0.1:27130/"},
                    "paradeeTts": {"url": "http://127.0.0.1:8855", "dir": str(paradee_dir)},
                },
            }
        ),
        encoding="utf-8",
    )
    sec_file.write_text(
        json.dumps({"schemaVersion": 1, "tokens": {"deepTutor": "test-secret-token"}}),
        encoding="utf-8",
    )

    monkeypatch.setenv(REGISTRY_ENV_VAR, str(reg_file))
    monkeypatch.delenv(SECRETS_ENV_VAR, raising=False)
    monkeypatch.delenv("PARADEE_TTS_DIR", raising=False)

    assert load_ecosystem_registry()["schemaVersion"] == 2
    assert get_service_url("ragManager") == "http://127.0.0.1:27130"
    assert get_service_url("missing", "http://127.0.0.1:9999") == "http://127.0.0.1:9999"
    assert get_app_entry("ragManager")["url"] == "http://127.0.0.1:27130"
    assert get_pentagram_token("deepTutor") == "test-secret-token"
    assert resolve_paradee_dir() == paradee_dir
    assert paradee_mod._resolve_paradee_dir() == paradee_dir

    # Missing registry/secrets degrade cleanly without raising
    monkeypatch.setenv(REGISTRY_ENV_VAR, str(tmp_path / "does-not-exist.json"))
    monkeypatch.setenv(SECRETS_ENV_VAR, str(tmp_path / "no-secrets.json"))
    assert load_ecosystem_registry() == {}
    assert get_pentagram_token("deepTutor") is None


def test_paradee_adapter_contains_no_hardcoded_user_path() -> None:
    source = Path(paradee_mod.__file__).read_text(encoding="utf-8")
    assert r"C:\Users\kazir" not in source


def test_verify_pentagram_bearer() -> None:
    assert verify_pentagram_bearer("Bearer abc123", expected_token="abc123") is True
    assert verify_pentagram_bearer("bearer abc123", expected_token="abc123") is True
    assert verify_pentagram_bearer("Bearer wrong", expected_token="abc123") is False
    assert verify_pentagram_bearer("Basic abc123", expected_token="abc123") is False
    assert verify_pentagram_bearer(None, expected_token="abc123") is False


class _StubApp:
    def __init__(self) -> None:
        self.middlewares: list[Any] = []

    def add_middleware(self, middleware_cls: Any) -> None:
        self.middlewares.append(middleware_cls)

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        body = b'{"ok": true}'
        await send(
            {
                "type": "http.response.start",
                "status": 200,
                "headers": [(b"content-type", b"application/json")],
            }
        )
        await send({"type": "http.response.body", "body": body})


def _asgi_get(
    middleware: PentagramBearerMiddleware,
    path: str,
    headers: dict[str, str] | None = None,
) -> int:
    raw_headers = [
        (k.lower().encode("latin-1"), v.encode("latin-1")) for k, v in (headers or {}).items()
    ]
    scope = {
        "type": "http",
        "method": "GET",
        "path": path,
        "headers": raw_headers,
    }
    captured: dict[str, Any] = {}

    async def receive() -> dict[str, Any]:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: dict[str, Any]) -> None:
        if message["type"] == "http.response.start":
            captured["status"] = message["status"]

    asyncio.run(middleware(scope, receive, send))
    return int(captured["status"])


def test_pentagram_auth_scoped_mode(monkeypatch, tmp_path: Path) -> None:
    sec_file = tmp_path / "secrets.json"
    sec_file.write_text(
        json.dumps({"tokens": {"deepTutor": "pentagram-tok-1"}}),
        encoding="utf-8",
    )
    monkeypatch.setenv(SECRETS_ENV_VAR, str(sec_file))
    monkeypatch.delenv("DEEPTUTOR_PENTAGRAM_AUTH", raising=False)

    stub = _StubApp()
    assert install_pentagram_auth(stub) is True
    assert stub.middlewares == [PentagramBearerMiddleware]
    mw = PentagramBearerMiddleware(stub)

    # Normal browser UI requests stay unaffected in default scoped mode
    assert _asgi_get(mw, "/api/ping") == 200

    # Cross-app header or /api/pentagram/* requires valid Bearer token
    assert _asgi_get(mw, "/api/pentagram/status") == 401
    assert _asgi_get(mw, "/api/ping", {"X-Pentagram-Client": "rag-manager"}) == 401
    assert _asgi_get(mw, "/api/pentagram/status", {"Authorization": "Bearer wrong"}) == 401
    assert (
        _asgi_get(mw, "/api/pentagram/status", {"Authorization": "Bearer pentagram-tok-1"}) == 200
    )
    assert (
        _asgi_get(
            mw,
            "/api/ping",
            {
                "X-Pentagram-Client": "rag-manager",
                "Authorization": "Bearer pentagram-tok-1",
            },
        )
        == 200
    )


def test_pentagram_auth_enforce_mode(monkeypatch, tmp_path: Path) -> None:
    sec_file = tmp_path / "secrets.json"
    sec_file.write_text(
        json.dumps({"tokens": {"deepTutor": "pentagram-tok-2"}}),
        encoding="utf-8",
    )
    monkeypatch.setenv(SECRETS_ENV_VAR, str(sec_file))
    monkeypatch.setenv("DEEPTUTOR_PENTAGRAM_AUTH", "enforce")

    mw = PentagramBearerMiddleware(_StubApp())

    assert _asgi_get(mw, "/health") == 200
    assert _asgi_get(mw, "/api/ping") == 401
    assert _asgi_get(mw, "/api/ping", {"Authorization": "Bearer pentagram-tok-2"}) == 200
    assert _asgi_get(mw, "/api/ping", {"X-Local-Token": "pentagram-tok-2"}) == 200


def test_pentagram_auth_host_origin_and_local_token_guards(monkeypatch, tmp_path: Path) -> None:
    sec_file = tmp_path / "secrets.json"
    sec_file.write_text(
        json.dumps({"tokens": {"deepTutor": "pentagram-tok-3"}}),
        encoding="utf-8",
    )
    monkeypatch.setenv(SECRETS_ENV_VAR, str(sec_file))
    monkeypatch.delenv("DEEPTUTOR_PENTAGRAM_AUTH", raising=False)
    monkeypatch.delenv("DEEPTUTOR_ALLOW_LAN", raising=False)

    assert verify_pentagram_bearer(None, expected_token="abc", local_token_header="abc") is True
    assert (
        verify_pentagram_bearer("Basic wrong", expected_token="abc", local_token_header="abc")
        is True
    )
    assert verify_pentagram_bearer(None, expected_token="abc", local_token_header="nope") is False

    mw = PentagramBearerMiddleware(_StubApp())

    # Valid loopback Host and Origin pass through
    assert (
        _asgi_get(
            mw,
            "/api/ping",
            {"Host": "127.0.0.1:8001", "Origin": "http://localhost:3782"},
        )
        == 200
    )
    # DNS rebinding Host rejected on all routes
    assert _asgi_get(mw, "/api/ping", {"Host": "evil.attacker.com:8001"}) == 403
    # Non-loopback or null Origin rejected on origin-guarded Pentagram routes
    assert _asgi_get(mw, "/api/pentagram/status", {"Origin": "https://evil.attacker.com"}) == 403
    assert _asgi_get(mw, "/api/pentagram/status", {"Origin": "null"}) == 403
    # X-Local-Token alias authenticates /api/pentagram/* routes
    assert _asgi_get(mw, "/api/pentagram/status", {"X-Local-Token": "pentagram-tok-3"}) == 200
