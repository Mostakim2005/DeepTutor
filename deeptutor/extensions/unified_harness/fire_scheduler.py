"""FSRS + Fractional Implicit Repetition (FIRe-lite) ``RetentionScheduler``.

Implements DeepTutor's ``RetentionScheduler`` protocol by subclassing
``SpacedRepetitionScheduler``:
  * Uses Pentagram FSRS math (``schedule_fsrs``) to update individual
    stability/difficulty/due intervals.
  * Propagates decaying implicit review credit upward to mastered ancestors
    when a descendant node is solved cleanly (``decay ** depth``).
  * Flags weak ancestors for diagnostic re-check when a descendant fails.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Mapping, Sequence
import time
from typing import Any

from deeptutor.extensions.pentagram.fsrs_scheduler import schedule_fsrs
from deeptutor.learning.models import (
    KnowledgeType,
    LearningEvidence,
    LearningProgress,
    RepetitionState,
)
from deeptutor.learning.scheduler import (
    DEFAULT_DESIRED_RETENTION,
    SpacedRepetitionScheduler,
)

DAY_SECONDS = 86_400.0
DEFAULT_FIRE_DECAY = 0.5
DEFAULT_FIRE_MAX_DEPTH = 3


def _evidence_to_rating(evidence: LearningEvidence) -> str:
    if evidence.result == "incorrect":
        return "again"
    if evidence.result == "partial" or evidence.hints_used > 0:
        return "hard"
    if evidence.quality is not None and evidence.quality >= 0.95 and evidence.attempt_count <= 1:
        return "easy"
    return "good"


def _ancestor_distances(
    progress: LearningProgress,
    kp_id: str,
    *,
    max_depth: int = DEFAULT_FIRE_MAX_DEPTH,
) -> list[tuple[str, int]]:
    prereq_map: dict[str, list[str]] = {}
    for module in progress.modules:
        for kp in module.knowledge_points:
            prereq_map[kp.id] = list(kp.prerequisite_ids)

    visited: set[str] = {kp_id}
    out: list[tuple[str, int]] = []
    queue: deque[tuple[str, int]] = deque((pid, 1) for pid in prereq_map.get(kp_id, ()))
    while queue:
        cur, depth = queue.popleft()
        if cur in visited or depth > max_depth:
            continue
        visited.add(cur)
        if cur in prereq_map:
            out.append((cur, depth))
            if depth < max_depth:
                for nxt in prereq_map.get(cur, ()):
                    if nxt not in visited:
                        queue.append((nxt, depth + 1))
    return out


class FireRetentionScheduler(SpacedRepetitionScheduler):
    """FSRS-backed ``RetentionScheduler`` with FIRe-lite ancestor credit propagation."""

    def __init__(
        self,
        *,
        desired_retention: float = DEFAULT_DESIRED_RETENTION,
        interval_sequences: Mapping[KnowledgeType, Sequence[float]] | None = None,
        decay: float = DEFAULT_FIRE_DECAY,
        max_depth: int = DEFAULT_FIRE_MAX_DEPTH,
        stability_boost_factor: float = 0.35,
    ) -> None:
        super().__init__(
            desired_retention=desired_retention,
            interval_sequences=interval_sequences,
        )
        self.decay = max(0.05, min(0.95, float(decay)))
        self.max_depth = max(1, int(max_depth))
        self.stability_boost_factor = max(0.0, float(stability_boost_factor))

    def schedule_review(
        self,
        state: RepetitionState,
        knowledge_type: KnowledgeType,
        evidence: LearningEvidence,
        *,
        now: float | None = None,
    ) -> RepetitionState:
        self.hydrate(state, knowledge_type)
        moment = float(evidence.timestamp if now is None else now)
        rating = _evidence_to_rating(evidence)
        fsrs_in: dict[str, Any] = {
            "fsrs_stability": max(0.1, float(state.stability)),
            "fsrs_difficulty": max(
                1.0,
                min(
                    10.0,
                    float(state.difficulty) * 10.0
                    if state.difficulty <= 1.0
                    else float(state.difficulty),
                ),
            ),
            "review_count": int(state.review_count),
            "streak": int(state.consecutive_correct),
            "lapses": int(state.lapse_count),
            "last_reviewed_at": state.last_review_at,
        }
        fsrs_out = schedule_fsrs(fsrs_in, rating, moment)  # type: ignore[arg-type]

        state.stability = float(fsrs_out["fsrs_stability"])
        # Normalize FSRS difficulty (1..10) into RepetitionState scale (0..1)
        state.difficulty = round(max(0.05, min(1.0, float(fsrs_out["fsrs_difficulty"]) / 10.0)), 4)
        state.review_count = int(fsrs_out["review_count"])
        state.lapse_count = int(fsrs_out["lapses"])
        state.consecutive_correct = int(fsrs_out["streak"])
        state.consecutive_wrong = 0 if rating != "again" else state.consecutive_wrong + 1
        state.last_review_at = moment
        state.last_scheduled_at = moment
        state.next_review_at = float(fsrs_out["due_at"])
        state.scheduled_after_failure = rating == "again"
        state.retrievability = 1.0 if rating != "again" else 0.35
        return state

    def propagate_implicit_credit(
        self,
        progress: LearningProgress,
        kp_id: str,
        evidence: LearningEvidence,
        *,
        now: float | None = None,
    ) -> dict[str, Any]:
        """Propagate FIRe-lite decaying credit upward on pass, or flag ancestors on fail."""
        moment = float(
            evidence.timestamp if now is None else (now if now is not None else time.time())
        )
        ancestors = _ancestor_distances(progress, kp_id, max_depth=self.max_depth)
        credited: list[dict[str, Any]] = []
        flagged: list[dict[str, Any]] = []

        for anc_id, depth in ancestors:
            weight = round(self.decay**depth, 4)
            rep = progress.repetition_states.get(anc_id)
            if evidence.result == "correct":
                if rep is None or rep.stability <= 0:
                    continue
                boost = 1.0 + (self.stability_boost_factor * weight)
                old_s = float(rep.stability)
                rep.stability = round(old_s * boost, 4)
                extra_days = (rep.stability - old_s) * 0.5
                rep.next_review_at = max(
                    rep.next_review_at, rep.next_review_at + extra_days * self._seconds_per_unit()
                )
                rep.retrievability = min(1.0, max(rep.retrievability, 0.9))
                credited.append(
                    {
                        "kp_id": anc_id,
                        "depth": depth,
                        "weight": weight,
                        "old_stability": old_s,
                        "new_stability": rep.stability,
                    }
                )
            elif evidence.result == "incorrect":
                progress.stage_failure_notes[anc_id] = f"recheck:fire_from:{kp_id}"
                if rep is not None:
                    rep.retrievability = round(max(0.1, rep.retrievability - (0.25 * weight)), 4)
                    rep.next_review_at = min(
                        rep.next_review_at,
                        moment + max(0.05, 1.0 - weight) * self._seconds_per_unit(),
                    )
                flagged.append({"kp_id": anc_id, "depth": depth, "weight": weight})

        return {"source_kp_id": kp_id, "credited": credited, "flagged_for_recheck": flagged}

    def apply_evidence_with_fire(
        self,
        progress: LearningProgress,
        kp_id: str,
        knowledge_type: KnowledgeType,
        evidence: LearningEvidence,
        *,
        now: float | None = None,
    ) -> dict[str, Any]:
        """Schedule ``kp_id`` via FSRS and run FIRe-lite ancestor propagation."""
        moment = float(evidence.timestamp if now is None else now)
        state = progress.repetition_states.get(kp_id) or self.get_initial_state(
            knowledge_type, now=moment, desired_retention=progress.desired_retention
        )
        self.schedule_review(state, knowledge_type, evidence, now=moment)
        progress.repetition_states[kp_id] = state
        propagation = self.propagate_implicit_credit(progress, kp_id, evidence, now=moment)
        progress.review_queue = self.build_review_queue(progress, now=moment)
        return {"state": state, "propagation": propagation}
