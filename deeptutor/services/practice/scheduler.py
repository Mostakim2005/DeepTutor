"""Deterministic, daily spaced repetition with adaptive recall intervals.

This is an SM-2-style cold-start policy, not a fitted FSRS model. Review events
are retained so a future scheduler can replay them without losing evidence.
"""

from __future__ import annotations

from datetime import datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DAY = 86400
Rating = Literal["again", "hard", "good", "easy"]


def day_bounds(timezone: str, now: float) -> tuple[float, float]:
    try:
        zone = ZoneInfo(timezone)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError("Unknown timezone") from exc
    today = datetime.fromtimestamp(now, zone).date()
    # Construct both midnights: a local day is not necessarily 24 hours (DST).
    return (
        datetime.combine(today, time.min, zone).timestamp(),
        datetime.combine(today + timedelta(days=1), time.min, zone).timestamp(),
    )


def schedule(state: dict, rating: Rating, now: float) -> dict:
    from deeptutor.extensions.pentagram import schedule_fsrs  # [FORK-HOOK: pentagram]

    return schedule_fsrs(state, rating, now)  # [FORK-HOOK: pentagram]
