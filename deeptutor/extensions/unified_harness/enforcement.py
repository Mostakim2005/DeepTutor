"""Configurable active-learning enforcement levels (0-3) and granular overrides.

Persisted atomically in ``data/user/settings/learning_enforcement.json``
(UTF-8 without BOM) with an in-process RLock and strict shape validation.
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
import tempfile
import threading
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from fastapi import APIRouter, FastAPI

logger = logging.getLogger(__name__)

_SETTINGS_LOCK = threading.RLock()

ENFORCEMENT_PRESETS: dict[str, dict[str, Any]] = {
    "level_0_reference": {
        "label": "Level 0 — Reference",
        "description": "Free exploration with no prerequisite locks or attempt gates.",
        "frontier_prerequisite_lock": False,
        "attempt_first_ui_lock": False,
        "worked_faded_cold_ladder": False,
        "sandbox_stem_verification": False,
        "personal_kg_3q_promotion_gate": False,
        "hints_enabled": True,
        "fresh_surface_retest": False,
    },
    "level_1_assisted_socratic": {
        "label": "Level 1 — Assisted Socratic",
        "description": "Guided questioning with hints open and Worked → Faded → Cold pacing.",
        "frontier_prerequisite_lock": False,
        "attempt_first_ui_lock": False,
        "worked_faded_cold_ladder": True,
        "sandbox_stem_verification": False,
        "personal_kg_3q_promotion_gate": False,
        "hints_enabled": True,
        "fresh_surface_retest": False,
    },
    "level_2_mastery_gated": {
        "label": "Level 2 — Mastery Gated (Default)",
        "description": (
            "Frontier prerequisite lock, attempt-first collapsed solutions, "
            "Worked → Faded → Cold ladder, and sandbox STEM verification."
        ),
        "frontier_prerequisite_lock": True,
        "attempt_first_ui_lock": True,
        "worked_faded_cold_ladder": True,
        "sandbox_stem_verification": True,
        "personal_kg_3q_promotion_gate": False,
        "hints_enabled": True,
        "fresh_surface_retest": False,
    },
    "level_3_strict_exam": {
        "label": "Level 3 — Strict Exam",
        "description": (
            "Zero-hint lockout until independent attempt, mandatory fresh-surface "
            "retest of misses, and 3-question personal KG promotion gate."
        ),
        "frontier_prerequisite_lock": True,
        "attempt_first_ui_lock": True,
        "worked_faded_cold_ladder": True,
        "sandbox_stem_verification": True,
        "personal_kg_3q_promotion_gate": True,
        "hints_enabled": False,
        "fresh_surface_retest": True,
    },
}

DEFAULT_ENFORCEMENT_LEVEL = "level_2_mastery_gated"
OVERRIDE_KEYS: tuple[str, ...] = (
    "frontier_prerequisite_lock",
    "attempt_first_ui_lock",
    "worked_faded_cold_ladder",
    "sandbox_stem_verification",
    "personal_kg_3q_promotion_gate",
    "hints_enabled",
    "fresh_surface_retest",
)


def default_enforcement_settings_path() -> Path:
    from deeptutor.services.path_service import get_path_service

    return get_path_service().user_data_dir / "settings" / "learning_enforcement.json"


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=".enforcement.", suffix=".tmp", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def _sanitize_settings(raw: dict[str, Any]) -> dict[str, Any]:
    level = str(raw.get("level") or DEFAULT_ENFORCEMENT_LEVEL).strip()
    if level not in ENFORCEMENT_PRESETS:
        raise ValueError(
            f"Unknown enforcement level {level!r}; expected one of {sorted(ENFORCEMENT_PRESETS)}."
        )
    raw_overrides = raw.get("overrides")
    overrides: dict[str, bool] = {}
    if isinstance(raw_overrides, dict):
        for key in OVERRIDE_KEYS:
            if key in raw_overrides:
                val = raw_overrides[key]
                if isinstance(val, bool):
                    overrides[key] = val
                elif val is not None:
                    raise ValueError(f"Override {key!r} must be a boolean.")
    return {
        "schemaVersion": 1,
        "level": level,
        "overrides": overrides,
    }


def load_enforcement_settings(settings_path: Path | str | None = None) -> dict[str, Any]:
    """Load persisted enforcement settings or return defaults when missing."""
    path = Path(settings_path) if settings_path is not None else default_enforcement_settings_path()
    with _SETTINGS_LOCK:
        if not path.is_file():
            return {"schemaVersion": 1, "level": DEFAULT_ENFORCEMENT_LEVEL, "overrides": {}}
        try:
            raw = json.loads(path.read_text(encoding="utf-8-sig"))
            if isinstance(raw, dict):
                return _sanitize_settings(raw)
        except (OSError, ValueError) as exc:
            logger.warning("Ignoring invalid learning_enforcement.json (%s); using defaults.", exc)
        return {"schemaVersion": 1, "level": DEFAULT_ENFORCEMENT_LEVEL, "overrides": {}}


def save_enforcement_settings(
    payload: dict[str, Any],
    *,
    settings_path: Path | str | None = None,
) -> dict[str, Any]:
    """Validate and atomically persist enforcement settings."""
    path = Path(settings_path) if settings_path is not None else default_enforcement_settings_path()
    sanitized = _sanitize_settings(payload)
    with _SETTINGS_LOCK:
        _atomic_write_json(path, sanitized)
    return get_effective_enforcement_policy(settings_path=path)


def get_effective_enforcement_policy(
    *,
    settings_path: Path | str | None = None,
) -> dict[str, Any]:
    """Return preset values merged with any explicit boolean overrides."""
    raw = load_enforcement_settings(settings_path)
    level = raw["level"]
    preset = ENFORCEMENT_PRESETS[level]
    flags = {key: bool(preset[key]) for key in OVERRIDE_KEYS}
    flags.update(raw["overrides"])
    return {
        "level": level,
        "label": preset["label"],
        "description": preset["description"],
        "overrides": dict(raw["overrides"]),
        "effective": flags,
        "presets": {
            k: {
                "label": v["label"],
                "description": v["description"],
                "flags": {fk: bool(v[fk]) for fk in OVERRIDE_KEYS},
            }
            for k, v in ENFORCEMENT_PRESETS.items()
        },
    }


def is_frontier_lock_enabled(*, settings_path: Path | str | None = None) -> bool:
    """Fast helper queried by ``policy.next_objective``."""
    return bool(
        get_effective_enforcement_policy(settings_path=settings_path)["effective"][
            "frontier_prerequisite_lock"
        ]
    )


def create_learning_enforcement_router(
    *,
    settings_path: Path | str | None = None,
) -> APIRouter:
    """Create ``/api/settings/learning-enforcement`` GET/PUT router."""
    from fastapi import APIRouter, HTTPException

    router = APIRouter(prefix="/api/settings", tags=["learning-enforcement"])

    @router.get("/learning-enforcement")
    async def get_learning_enforcement() -> dict[str, Any]:
        return get_effective_enforcement_policy(settings_path=settings_path)

    @router.put("/learning-enforcement")
    async def put_learning_enforcement(payload: dict[str, Any]) -> dict[str, Any]:
        try:
            return save_enforcement_settings(payload, settings_path=settings_path)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    return router


def mount_learning_enforcement_routes(app: FastAPI) -> bool:
    """Mount ``/api/settings/learning-enforcement`` on *app*."""
    app.include_router(create_learning_enforcement_router())
    logger.info(
        "Learning enforcement settings routes mounted at /api/settings/learning-enforcement"
    )
    return True
