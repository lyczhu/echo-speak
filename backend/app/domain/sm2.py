from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta

MIN_EF = 1.3


@dataclass(frozen=True)
class Sm2State:
    ef: float
    interval: int
    reps: int
    lapses: int
    due_at: datetime


def review(state: Sm2State, quality: int, now: datetime | None = None) -> Sm2State:
    # Timestamps stay naive UTC to match the DateTime columns in the schema.
    now = now or datetime.now(UTC).replace(tzinfo=None)
    ease = state.ef + (0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02))
    ef = max(MIN_EF, round(ease, 2))

    if quality < 3:
        return replace(
            state,
            ef=ef,
            interval=1,
            reps=0,
            lapses=state.lapses + 1,
            due_at=now + timedelta(days=1),
        )

    reps = state.reps + 1
    # Grow by the ease stored from the previous review: this review's ease applies from the next
    # interval on.
    interval = 1 if reps == 1 else 6 if reps == 2 else round(state.interval * state.ef)
    return replace(
        state, ef=ef, interval=interval, reps=reps, due_at=now + timedelta(days=interval)
    )
