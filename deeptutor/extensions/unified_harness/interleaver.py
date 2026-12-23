"""Interleaved practice mixer and error-type remediation micro-drills."""

from __future__ import annotations

import time
from typing import Any

from deeptutor.extensions.pentagram.anki_proxy import build_xref_id
from deeptutor.extensions.unified_harness.diagnostic import frontier_unlocked_nodes
from deeptutor.learning.models import ErrorRecord, ErrorType, LearningProgress
from deeptutor.learning.policy import find_knowledge_point, is_mastered

_ERROR_DRILL_TEMPLATES: dict[ErrorType, dict[str, str]] = {
    ErrorType.KNOWLEDGE_STRUCTURAL: {
        "drill_type": "prerequisite_rebuild",
        "prompt": "State the core definition and prerequisite relationship from memory without notes.",
        "tag": "remediation::structural",
    },
    ErrorType.UNDERSTANDING_DEVIATION: {
        "drill_type": "contrastive_example",
        "prompt": "Explain the difference between your misconception and the correct rule using one counterexample.",
        "tag": "remediation::deviation",
    },
    ErrorType.APPLICATION_ERROR: {
        "drill_type": "worked_faded_cold",
        "prompt": "Solve a fresh isomorphic problem end-to-end, checking units/boundary conditions.",
        "tag": "remediation::application",
    },
    ErrorType.METACOGNITIVE: {
        "drill_type": "confidence_calibration",
        "prompt": "Rate confidence (0-100%) before solving, then note the exact verification check you skipped.",
        "tag": "remediation::metacognitive",
    },
}


def _ladder_stage(progress: LearningProgress, kp_id: str) -> str:
    attempts = [
        att for att in progress.quiz_attempts if att.knowledge_point_id == kp_id and not att.voided
    ]
    if any(att.independent and att.is_correct for att in attempts):
        return "cold"
    if attempts or kp_id in progress.explained_objectives:
        return "faded"
    return "worked"


def build_interleaved_batch(
    progress: LearningProgress,
    *,
    last_kp_id: str = "",
    decaying_count: int = 2,
    now: float | None = None,
) -> list[dict[str, Any]]:
    """Build an interleaved practice batch: 1 frontier + up to 2 decaying/confusable concepts.

    Blocks back-to-back repetition of ``last_kp_id`` whenever another candidate exists.
    """
    moment = time.time() if now is None else now
    batch: list[dict[str, Any]] = []
    chosen: set[str] = set()

    # 1. Pick 1 unlocked frontier concept (avoiding last_kp_id if alternatives exist)
    frontier_ids = frontier_unlocked_nodes(progress)
    frontier_candidates = [fid for fid in frontier_ids if fid != last_kp_id] or frontier_ids
    if frontier_candidates:
        fid = frontier_candidates[0]
        kp, mid, _mname = find_knowledge_point(progress, fid)
        batch.append(
            {
                "knowledge_point_id": fid,
                "name": kp.name if kp else fid,
                "module_id": mid,
                "role": "frontier",
                "ladder_stage": _ladder_stage(progress, fid),
                "reason": "Next unlocked frontier objective.",
            }
        )
        chosen.add(fid)

    # 2. Pick up to `decaying_count` decaying / active-error concepts
    active_error_ids = {
        err.knowledge_point_id
        for err in progress.error_records
        if err.status in {"active", "retrying"}
    }
    scored_pool: list[tuple[float, str, str]] = []
    for module in progress.modules:
        for kp in module.knowledge_points:
            if kp.id in chosen:
                continue
            rep = progress.repetition_states.get(kp.id)
            if not is_mastered(progress, kp) and kp.id not in active_error_ids:
                continue
            overdue_bonus = 0.0
            retrievability = 1.0
            if rep is not None:
                retrievability = float(rep.retrievability)
                if rep.next_review_at <= moment:
                    overdue_bonus = min(1.0, (moment - rep.next_review_at) / (86_400.0 * 7.0))
            error_bonus = 1.2 if kp.id in active_error_ids else 0.0
            repeat_penalty = -5.0 if kp.id == last_kp_id else 0.0
            score = error_bonus + (1.0 - retrievability) + overdue_bonus + repeat_penalty
            role = "remediation" if kp.id in active_error_ids else "decaying"
            scored_pool.append((score, kp.id, role))

    scored_pool.sort(key=lambda item: item[0], reverse=True)
    for _score, kp_id, role in scored_pool:
        if len(batch) >= 1 + max(0, decaying_count):
            break
        if kp_id == last_kp_id and any(
            c[1] != last_kp_id and c[1] not in chosen for c in scored_pool
        ):
            continue
        kp, mid, _mname = find_knowledge_point(progress, kp_id)
        batch.append(
            {
                "knowledge_point_id": kp_id,
                "name": kp.name if kp else kp_id,
                "module_id": mid,
                "role": role,
                "ladder_stage": _ladder_stage(progress, kp_id),
                "reason": "Active error remediation."
                if role == "remediation"
                else "Decaying retention review.",
            }
        )
        chosen.add(kp_id)

    return batch


def build_error_remediation_drill(
    error_record: ErrorRecord,
    *,
    kp_name: str = "",
    source_id: str = "",
) -> dict[str, Any]:
    """Generate a targeted micro-drill and Anki card draft from an ``ErrorRecord``."""
    template = _ERROR_DRILL_TEMPLATES.get(
        error_record.error_type,
        _ERROR_DRILL_TEMPLATES[ErrorType.APPLICATION_ERROR],
    )
    label = kp_name or error_record.knowledge_point_id
    context_note = (
        error_record.ai_confirmation or error_record.self_attribution or "Missed attempt."
    )
    xref_id = build_xref_id("remediation", source_id or error_record.id, 1, label)
    return {
        "error_id": error_record.id,
        "knowledge_point_id": error_record.knowledge_point_id,
        "error_type": error_record.error_type.value,
        "drill_type": template["drill_type"],
        "prompt": f"[{label}] {template['prompt']}",
        "anki_card": {
            "xref_id": xref_id,
            "front": f"{label} ({error_record.error_type.value}): {template['prompt']}",
            "back": f"Diagnostic note: {context_note}",
            "tags": ["deeptutor", f"kp::{error_record.knowledge_point_id}", template["tag"]],
        },
    }
