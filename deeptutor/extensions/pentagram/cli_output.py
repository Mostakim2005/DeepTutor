"""Standardized JSON output and exit codes for ``deeptutor_cli`` automation.

Exit codes aligned with the Pentagram Integration Contract:
  * ``0`` — success
  * ``1`` — runtime failure
  * ``2`` — validation / usage error
  * ``3`` — dependency or peer service unreachable
"""

from __future__ import annotations

import json
import sys
from typing import Any, Callable, TextIO

EXIT_OK = 0
EXIT_RUNTIME_ERROR = 1
EXIT_VALIDATION_ERROR = 2
EXIT_UNREACHABLE = 3


def resolve_output_format(fmt: str | None = None, *, json_flag: bool = False) -> str:
    """Resolve ``--format`` + ``--json`` alias into ``'json'`` or ``'text'``."""
    if json_flag:
        return "json"
    normalized = (fmt or "text").strip().lower()
    return "json" if normalized == "json" else "text"


def format_cli_envelope(
    data: Any = None,
    *,
    ok: bool = True,
    error: str | None = None,
    exit_code: int = EXIT_OK,
) -> dict[str, Any]:
    """Build the standard Pentagram CLI JSON envelope."""
    return {
        "ok": bool(ok),
        "exit_code": int(exit_code),
        "data": data,
        "error": error,
    }


def emit_cli_result(
    data: Any = None,
    *,
    fmt: str = "text",
    json_flag: bool = False,
    ok: bool = True,
    error: str | None = None,
    exit_code: int = EXIT_OK,
    text_renderer: Callable[[Any], None] | None = None,
    stream: TextIO | None = None,
) -> int:
    """Emit either structured JSON or human-readable output and return *exit_code*."""
    mode = resolve_output_format(fmt, json_flag=json_flag)
    target = stream or sys.stdout
    if mode == "json":
        envelope = format_cli_envelope(data, ok=ok, error=error, exit_code=exit_code)
        target.write(json.dumps(envelope, ensure_ascii=False, indent=2) + "\n")
        target.flush()
    elif text_renderer is not None:
        text_renderer(data)
    elif error:
        target.write(f"Error: {error}\n")
        target.flush()
    elif data is not None:
        target.write(f"{data}\n")
        target.flush()
    return int(exit_code)
