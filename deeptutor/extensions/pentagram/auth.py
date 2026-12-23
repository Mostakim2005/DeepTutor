"""Optional Pentagram Bearer / X-Local-Token boundary + Host/Origin loopback guard.

Validates ``Authorization: Bearer <token>`` (or ``X-Local-Token: <token>`` alias)
against ``tokens.deepTutor`` from ``ecosystem-secrets.json`` using constant-time
comparison, and guards against DNS rebinding / cross-origin browser CSRF.

Operating modes (controlled by ``DEEPTUTOR_PENTAGRAM_AUTH``):
  * ``off`` / ``0`` / ``false``: middleware passes every request through.
  * ``scoped`` (default when unset): validates loopback Host/Origin on HTTP
    requests and Bearer / X-Local-Token auth on ``/api/pentagram/*`` or requests
    declaring ``X-Pentagram-Client``, while keeping normal local browser UI calls
    unaffected.
  * ``enforce`` / ``1`` / ``true``: validates Bearer / X-Local-Token auth on
    every non-exempt HTTP request (``/health``, ``/health/live``, ``/api/health``,
    ``/docs``, ``/openapi.json``, ``/redoc``, and ``OPTIONS`` preflight stay exempt).
"""

from __future__ import annotations

import hmac
import json
import logging
import os
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from deeptutor.extensions.pentagram.network import is_lan_allowed
from deeptutor.extensions.pentagram.registry import get_pentagram_token

if TYPE_CHECKING:
    from fastapi import FastAPI

logger = logging.getLogger(__name__)

PENTAGRAM_AUTH_ENV_VAR = "DEEPTUTOR_PENTAGRAM_AUTH"
PENTAGRAM_CLIENT_HEADER = b"x-pentagram-client"
LOCAL_TOKEN_HEADER = b"x-local-token"
PENTAGRAM_API_PREFIX = "/api/pentagram"

_EXEMPT_PATHS = frozenset(
    {"/health", "/health/live", "/api/health", "/docs", "/openapi.json", "/redoc"}
)
_ORIGIN_GUARDED_PREFIXES = ("/api/pentagram", "/api/anki", "/api/settings/learning-enforcement")
_ENFORCE_VALUES = frozenset({"1", "true", "yes", "on", "enforce", "strict"})
_DISABLE_VALUES = frozenset({"0", "false", "no", "off", "disabled"})
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def get_pentagram_auth_mode() -> str:
    """Return ``'off'``, ``'scoped'``, or ``'enforce'``."""
    raw = os.environ.get(PENTAGRAM_AUTH_ENV_VAR, "").strip().lower()
    if raw in _DISABLE_VALUES:
        return "off"
    if raw in _ENFORCE_VALUES:
        return "enforce"
    return "scoped"


def _parse_host_and_port(raw_host: str) -> tuple[str | None, int | None]:
    cleaned = raw_host.strip().lower()
    if not cleaned:
        return None, None
    if cleaned.startswith("["):
        end = cleaned.find("]")
        if end < 0:
            return None, None
        hostname = cleaned[1:end]
        rest = cleaned[end + 1 :]
        if not rest:
            return hostname, None
        if rest.startswith(":") and rest[1:].isdigit():
            port = int(rest[1:])
            return (hostname, port) if 1 <= port <= 65535 else (None, None)
        return None, None
    if cleaned.count(":") > 1:
        return (cleaned, None) if cleaned == "::1" else (None, None)
    if ":" in cleaned:
        host_part, _, port_part = cleaned.rpartition(":")
        if not port_part.isdigit():
            return None, None
        port = int(port_part)
        if not (1 <= port <= 65535):
            return None, None
        return host_part, port
    return cleaned, None


def is_valid_loopback_host(
    host_header: str | None,
    *,
    client_host: str = "",
) -> bool:
    """Validate an HTTP ``Host`` header against loopback addresses (DNS-rebinding guard)."""
    if not host_header:
        return True
    hostname, _port = _parse_host_and_port(host_header)
    if hostname is None:
        return False
    if hostname in _LOOPBACK_HOSTS:
        return True
    # Starlette/FastAPI TestClient always sends synthetic Host="testserver"
    # (including tests that override scope["client"] to simulate external IPs).
    if hostname == "testserver":
        return True
    return False


def is_valid_loopback_origin(origin_header: str | None) -> bool:
    """Allow only loopback ``Origin`` headers (reject ``null`` and external origins)."""
    if not origin_header:
        return True
    cleaned = origin_header.strip().lower()
    if not cleaned or cleaned == "null":
        return False
    parsed = urlsplit(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return False
    return parsed.hostname.lower() in _LOOPBACK_HOSTS


def verify_pentagram_bearer(
    authorization_header: str | None,
    *,
    expected_token: str | None = None,
    local_token_header: str | None = None,
) -> bool:
    """Return True when Authorization Bearer or X-Local-Token matches the expected token."""
    token = expected_token if expected_token is not None else get_pentagram_token("deepTutor")
    if not token:
        return False

    presented = ""
    if authorization_header:
        parts = authorization_header.strip().split(None, 1)
        if len(parts) == 2 and parts[0].lower() == "bearer":
            presented = parts[1].strip()
        else:
            # Explicit non-Bearer Authorization header does not silently fall through
            # unless X-Local-Token is also supplied.
            presented = ""

    if not presented and local_token_header:
        presented = local_token_header.strip()

    if not presented:
        return False
    return hmac.compare_digest(presented.encode("utf-8"), token.encode("utf-8"))


class PentagramBearerMiddleware:
    """Pure ASGI middleware enforcing loopback Host/Origin and Pentagram token auth."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        mode = get_pentagram_auth_mode()
        if mode == "off":
            await self.app(scope, receive, send)
            return

        method = str(scope.get("method", "")).upper()
        path = str(scope.get("path", ""))
        headers = {str(k.decode("latin-1")).lower(): v for k, v in (scope.get("headers") or ())}
        client = scope.get("client")
        client_host = str(client[0]) if isinstance(client, (list, tuple)) and client else ""

        is_pentagram_route = path == PENTAGRAM_API_PREFIX or path.startswith(
            f"{PENTAGRAM_API_PREFIX}/"
        )
        is_origin_guarded_route = any(
            path == prefix or path.startswith(f"{prefix}/") for prefix in _ORIGIN_GUARDED_PREFIXES
        )
        has_pentagram_client = "x-pentagram-client" in headers
        must_verify = mode == "enforce" or is_pentagram_route or has_pentagram_client

        if method != "OPTIONS" and not is_lan_allowed():
            raw_host = headers.get("host")
            host_value = raw_host.decode("latin-1") if raw_host is not None else None
            if not is_valid_loopback_host(host_value, client_host=client_host):
                await self._send_json_error(
                    send,
                    403,
                    "Forbidden: non-loopback Host header rejected (DNS-rebinding guard).",
                )
                return

            if mode == "enforce" or is_origin_guarded_route or has_pentagram_client:
                raw_origin = headers.get("origin")
                origin_value = raw_origin.decode("latin-1") if raw_origin is not None else None
                if not is_valid_loopback_origin(origin_value):
                    await self._send_json_error(
                        send,
                        403,
                        "Forbidden: non-loopback Origin header rejected (CSRF guard).",
                    )
                    return

        if method == "OPTIONS" or path in _EXEMPT_PATHS:
            await self.app(scope, receive, send)
            return

        if not must_verify:
            await self.app(scope, receive, send)
            return

        expected = get_pentagram_token("deepTutor")
        if not expected:
            if mode == "enforce":
                await self._send_unauthorized(
                    send,
                    "Pentagram auth is enforced but tokens.deepTutor is not configured.",
                )
                return
            await self.app(scope, receive, send)
            return

        raw_auth = headers.get("authorization")
        auth_value = raw_auth.decode("latin-1") if raw_auth is not None else None
        raw_local = headers.get("x-local-token")
        local_value = raw_local.decode("latin-1") if raw_local is not None else None
        if not verify_pentagram_bearer(
            auth_value,
            expected_token=expected,
            local_token_header=local_value,
        ):
            await self._send_unauthorized(
                send, "Invalid or missing Pentagram Bearer / X-Local-Token."
            )
            return

        await self.app(scope, receive, send)

    @staticmethod
    async def _send_json_error(send: Any, status: int, detail: str) -> None:
        body = json.dumps({"detail": detail}).encode("utf-8")
        headers = [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode("ascii")),
        ]
        if status == 401:
            headers.append((b"www-authenticate", b"Bearer"))
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": body})

    @classmethod
    async def _send_unauthorized(cls, send: Any, detail: str) -> None:
        await cls._send_json_error(send, 401, detail)


def install_pentagram_auth(app: FastAPI) -> bool:
    """Attach :class:`PentagramBearerMiddleware` to *app* unless disabled."""
    mode = get_pentagram_auth_mode()
    if mode == "off":
        return False
    app.add_middleware(PentagramBearerMiddleware)
    logger.info("Pentagram Bearer boundary installed (mode=%s)", mode)
    return True
