"""Optional 3-question Active Gate for promoting AI staging notes into verified ``personal_kg``."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from deeptutor.extensions.transformations.export_bridge import (
    _atomic_write_text,
    _try_live_obsidian_patch_frontmatter,
    resolve_vault_dir,
)

DEFAULT_PROMOTION_QUESTIONS: tuple[str, ...] = (
    "In your own words, what is the core claim or mechanism in this note?",
    "What concrete prerequisite or assumption does this claim depend on?",
    "Where could this fail or be confused with a nearby concept?",
)


def evaluate_promotion_gate(
    answers: list[str],
    *,
    min_words_per_answer: int = 4,
    required_count: int = 3,
) -> dict[str, Any]:
    """Validate that the learner passed the 3-question active gate before promoting."""
    cleaned = [str(a or "").strip() for a in answers]
    passing = [a for a in cleaned if len(a.split()) >= min_words_per_answer]
    passed = len(passing) >= required_count
    return {
        "passed": passed,
        "answered_count": len(passing),
        "required_count": required_count,
        "questions": list(DEFAULT_PROMOTION_QUESTIONS),
        "reason": (
            "Active promotion gate cleared."
            if passed
            else f"Provide at least {required_count} substantive answers ({min_words_per_answer}+ words each) to promote into personal_kg."
        ),
    }


def promote_staging_note(
    rel_path: str,
    answers: list[str],
    *,
    gate_enabled: bool = True,
    vault_dir: Path | str | None = None,
) -> dict[str, Any]:
    """Promote a ``DeepTutor/Staging/`` note into verified ``personal_kg`` when gated checks pass."""
    gate = (
        evaluate_promotion_gate(answers)
        if gate_enabled
        else {
            "passed": True,
            "answered_count": len(answers),
            "required_count": 0,
            "reason": "Gate disabled.",
        }
    )
    if not gate["passed"]:
        return {"promoted": False, "rel_path": rel_path, "gate": gate, "transport": "none"}

    now_iso = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    patch = {
        "status": "verified",
        "graph_tier": "personal_kg",
        "promoted_at": now_iso,
        "promotion_verified_by": "active_gate_3q" if gate_enabled else "manual",
    }
    if _try_live_obsidian_patch_frontmatter(rel_path, patch):
        return {"promoted": True, "rel_path": rel_path, "gate": gate, "transport": "live_patched"}

    resolved_vault = resolve_vault_dir(vault_dir)
    if resolved_vault is None:
        return {
            "promoted": False,
            "rel_path": rel_path,
            "gate": gate,
            "transport": "none",
            "error": "Vault not found.",
        }

    from deeptutor.capabilities.obsidian import vault as vault_ops

    target = vault_ops._safe_join(resolved_vault, rel_path)
    if not target.is_file():
        return {
            "promoted": False,
            "rel_path": rel_path,
            "gate": gate,
            "transport": "none",
            "error": "Note not found.",
        }

    fm, body = vault_ops.split_frontmatter(vault_ops._read_text_exact(target))
    fm.update(patch)
    _atomic_write_text(target, vault_ops._compose_note(fm, body))
    return {"promoted": True, "rel_path": rel_path, "gate": gate, "transport": "disk_patched"}
