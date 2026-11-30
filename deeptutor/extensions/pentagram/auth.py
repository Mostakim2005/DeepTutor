"""Optional Pentagram Bearer token boundary for cross-app HTTP calls.

Validates ``Authorization: Bearer <token>`` against ``tokens.deepTutor`` from
``ecosystem-secrets.json`` using constant-time comparison.

Operating modes (controlled by ``DEEPTUTOR_PENTAGRAM_AUTH``):
  * ``off`` / ``0`` / ``false``: middleware passes every request through.
  * ``scoped`` (default when unset): validates Bearer tokens on requests that
    either target ``/api/pentagram/*`` or declare ``X-Pentagram-Client``, while
    keeping normal local browser UI calls unaffected.
  * ``enforce`` / ``1`` / ``true``: validates Bearer tokens on every non-exempt
    HTTP request (``/health``, ``/api/health``, ``/docs``, ``/openapi.json``,
    and ``OPTIONS`` preflight stay exempt).
"""

from __future__ import annotations

import hmac
import json
import logging
import os
from typing import TYPE_CHECKING, Any

from deeptutor.extensions.pentagram.registry import get_pentagram_token

if TYPE_CHECKING:
    from fastapi import FastAPI

logger = logging.getLogger(__name__)

PENTAGRAM_AUTH_ENV_VAR = "DEEPTUTOR_PENTAGRAM_AUTH"
PENTAGRAM_CLIENT_HEADER = b"x-pentagram-client"
PENTAGRAM_API_PREFIX = "/api/pentagram"

_EXEMPT_PATHS = frozenset({"/health", "/api/health", "/docs", "/openapi.json", "/redoc"})
_ENFORCE_VALUES = frozenset({"1", "true", "yes", "on", "enforce", "strict"})
_DISABLE_VALUES = frozenset({"0", "false", "no", "off", "disabled"})


def get_pentagram_auth_mode() -> str:
    """Return ``'off'``, ``'scoped'``, or ``'enforce'``."""
    raw = os.environ.get(PENTAGRAM_AUTH_ENV_VAR, "").strip().lower()
    if raw in _DISABLE_VALUES:
        return "off"
    if raw in _ENFORCE_VALUES:
        return "enforce"
    return "scoped"


def verify_pentagram_bearer(
    authorization_header: str | None,
    *,
    expected_token: str | None = None,
) -> bool:
    """Return True when *authorization_header* carries the expected Bearer token."""
    token = expected_token if expected_token is not None else get_pentagram_token("deepTutor")
    if not token or not authorization_header:
        return False

    parts = authorization_header.strip().split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return False

    presented = parts[1].strip()
    if not presented:
        return False
    return hmac.compare_digest(presented.encode("utf-8"), token.encode("utf-8"))


class PentagramBearerMiddleware:
    """Pure ASGI middleware enforcing the Pentagram Bearer token boundary."""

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
        if method == "OPTIONS" or path in _EXEMPT_PATHS:
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers") or ())
        is_pentagram_route = path == PENTAGRAM_API_PREFIX or path.startswith(
            f"{PENTAGRAM_API_PREFIX}/"
        )
        has_pentagram_client = PENTAGRAM_CLIENT_HEADER in headers

        must_verify = mode == "enforce" or is_pentagram_route or has_pentagram_client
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

        raw_auth = headers.get(b"authorization")
        auth_value = raw_auth.decode("latin-1") if raw_auth is not None else None
        if not verify_pentagram_bearer(auth_value, expected_token=expected):
            await self._send_unauthorized(send, "Invalid or missing Pentagram Bearer token.")
            return

        await self.app(scope, receive, send)

    @staticmethod
    async def _send_unauthorized(send: Any, detail: str) -> None:
        body = json.dumps({"detail": detail}).encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": 401,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode("ascii")),
                    (b"www-authenticate", b"Bearer"),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})


def install_pentagram_auth(app: FastAPI) -> bool:
    """Attach :class:`PentagramBearerMiddleware` to *app* unless disabled."""
    mode = get_pentagram_auth_mode()
    if mode == "off":
        return False
    app.add_middleware(PentagramBearerMiddleware)
    logger.info("Pentagram Bearer boundary installed (mode=%s)", mode)
    return True
