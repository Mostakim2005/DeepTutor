"""FSRS spaced-repetition scheduler adapter with review-event replay.

Uses the MIT-licensed ``fsrs`` package when installed and falls back to a
deterministic FSRS-4.5 stability/difficulty approximation when ``fsrs`` is not
present in the environment. Preserves every field expected by DeepTutor's
practice store (``interval_days``, ``ease``, ``streak``, ``lapses``,
``due_at``, ``last_review_at``, ``review_count``, ``version``) while adding
FSRS memory-state fields (``fsrs_stability``, ``fsrs_difficulty``,
``scheduler``).
"""

from __future__ import annotations

from datetime import datetime, timezone
import math
from typing import Any, Literal

DAY = 86400
Rating = Literal["again", "hard", "good", "easy"]

_VALID_RATINGS = frozenset({"again", "hard", "good", "easy"})
_RATING_TO_GRADE = {"again": 1, "hard": 2, "good": 3, "easy": 4}
# Standard FSRS-4.5 initial stability defaults (days) for grades 1..4
_INIT_STABILITY = {1: 0.4, 2: 0.9, 3: 2.4, 4: 5.8}
_INIT_DIFFICULTY = {1: 7.2, 2: 6.0, 3: 5.0, 4: 3.8}


def _try_schedule_with_fsrs_lib(
    state: dict[str, Any],
    rating: Rating,
    now: float,
) -> tuple[float, float, float] | None:
    """Delegate to the ``fsrs`` library when installed; return (interval_days, S, D) or None."""
    try:
        from fsrs import Card, Scheduler  # type: ignore[import-not-found]
        from fsrs import Rating as FsrsRating
    except ImportError:
        return None

    rating_map = {
        "again": FsrsRating.Again,
        "hard": FsrsRating.Hard,
        "good": FsrsRating.Good,
        "easy": FsrsRating.Easy,
    }
    now_dt = datetime.fromtimestamp(now, tz=timezone.utc)
    card = Card()
    if state.get("fsrs_stability") is not None:
        card.stability = float(state["fsrs_stability"])
    if state.get("fsrs_difficulty") is not None:
        card.difficulty = float(state["fsrs_difficulty"])
    if state.get("last_review_at"):
        card.last_review = datetime.fromtimestamp(float(state["last_review_at"]), tz=timezone.utc)

    scheduler = Scheduler()
    next_card, _review_log = scheduler.review_card(card, rating_map[rating], review_datetime=now_dt)
    delta_days = max(10 / 1440, (next_card.due - now_dt).total_seconds() / DAY)
    stability = float(getattr(next_card, "stability", delta_days) or delta_days)
    difficulty = float(getattr(next_card, "difficulty", 5.0) or 5.0)
    return delta_days, stability, difficulty


def _schedule_fsrs_fallback(
    state: dict[str, Any],
    rating: Rating,
    now: float,
) -> tuple[float, float, float]:
    """Deterministic FSRS-4.5 fallback when the optional ``fsrs`` package is absent."""
    grade = _RATING_TO_GRADE[rating]
    review_count = int(state.get("review_count", 0))
    prev_stability = state.get("fsrs_stability")
    prev_difficulty = state.get("fsrs_difficulty")

    if review_count == 0 or prev_stability is None or prev_difficulty is None:
        stability = _INIT_STABILITY[grade]
        difficulty = _INIT_DIFFICULTY[grade]
        interval_days = (10 / 1440) if rating == "again" else stability
        return interval_days, round(stability, 4), round(difficulty, 4)

    s = max(0.1, float(prev_stability))
    d = min(10.0, max(1.0, float(prev_difficulty)))
    last_review = float(state.get("last_review_at") or now)
    elapsed_days = max(0.0, (now - last_review) / DAY)
    retrievability = math.pow(1.0 + elapsed_days / (9.0 * s), -1.0)

    # Update difficulty (mean-reversion toward 5.0)
    d = min(10.0, max(1.0, d - 0.55 * (grade - 3) + 0.05 * (5.0 - d)))

    if rating == "again":
        stability = max(0.25, s * 0.28)
        interval_days = 10 / 1440
    else:
        bonus = 0.8 if rating == "hard" else (1.3 if rating == "easy" else 1.0)
        growth = 1.0 + math.exp(0.95) * (11.0 - d) * math.pow(s, -0.15) * (
            math.exp(0.65 * (1.0 - retrievability)) - 1.0
        )
        stability = max(1.0, s * max(1.15, growth) * bonus)
        interval_days = stability

    return interval_days, round(stability, 4), round(d, 4)


def schedule_fsrs(state: dict[str, Any], rating: Rating, now: float) -> dict[str, Any]:
    """Compute the next FSRS-aligned review state while keeping full SM-2 schema parity."""
    if rating not in _VALID_RATINGS:
        raise ValueError("Unknown review rating")

    ease = float(state.get("ease", 2.5))
    streak = int(state.get("streak", 0))
    lapses = int(state.get("lapses", 0))

    result = _try_schedule_with_fsrs_lib(state, rating, now)
    engine = "fsrs"
    if result is None:
        result = _schedule_fsrs_fallback(state, rating, now)
        engine = "fsrs-fallback"

    raw_interval, stability, difficulty = result
    if rating == "again":
        streak = 0
        lapses += 1
        ease = max(1.3, ease - 0.2)
    elif rating == "hard":
        streak = 0
        ease = max(1.3, ease - 0.15)
    else:
        streak += 1
        if rating == "easy":
            ease = min(3.0, ease + 0.15)

    interval = min(365.0, round(raw_interval, 3))
    return {
        "interval_days": interval,
        "ease": round(ease, 3),
        "streak": streak,
        "lapses": lapses,
        "due_at": now + interval * DAY,
        "last_review_at": now,
        "review_count": int(state.get("review_count", 0)) + 1,
        "version": int(state.get("version", 0)) + 1,
        "fsrs_stability": stability,
        "fsrs_difficulty": difficulty,
        "scheduler": engine,
    }


def replay_review_events(
    events: list[dict[str, Any]], initial_state: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Replay historical ``review_events`` chronologically into an FSRS state."""
    state: dict[str, Any] = dict(initial_state or {})
    ordered = sorted(events, key=lambda e: float(e.get("reviewed_at") or e.get("timestamp") or 0.0))
    for event in ordered:
        rating = str(event.get("rating") or "").strip().lower()
        if rating not in _VALID_RATINGS:
            continue
        reviewed_at = float(event.get("reviewed_at") or event.get("timestamp") or 0.0)
        state = schedule_fsrs(state, rating, reviewed_at)  # type: ignore[arg-type]
    return state
