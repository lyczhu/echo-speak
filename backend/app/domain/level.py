from dataclasses import dataclass
from typing import Literal, cast

Level = Literal[1, 2, 3]
Reason = Literal["manual", "auto_up", "auto_down", "none"]
SPEAKING_BLOCKING_DROP = 4
SPEAKING_QUIET_LIMIT = 1


@dataclass(frozen=True)
class ExpressionSession:
    blocking: int
    repeats: int
    adopted: int


def clamp(value: int) -> Level:
    return cast(Level, min(3, max(1, value)))


def next_level(
    current: Level, recent_scores: list[float], manual: str | None = None
) -> tuple[Level, Reason]:
    if manual == "too_hard":
        return clamp(current - 1), "manual"
    if manual == "too_easy":
        return clamp(current + 1), "manual"

    last_two = recent_scores[-2:]
    # One bad session can be a single misheard sentence; two in a row is the downgrade evidence.
    if len(last_two) == 2 and all(score < 50 for score in last_two):
        return clamp(current - 1), "auto_down"
    if len(last_two) == 2 and all(score >= 80 for score in last_two) and current < 3:
        return clamp(current + 1), "auto_up"
    return current, "none"


def next_speaking_level(
    current: Level, recent: list[ExpressionSession], listening: Level
) -> tuple[Level, Reason]:
    """Expression moves on its own evidence: wording feedback and whether the retake landed.
    Understanding leads production, so an upgrade never passes the listening level."""
    if not recent:
        return current, "none"

    last = recent[-1]
    # A repeat that was issued but missed is direct evidence the learner could not yet say it.
    if last.repeats and not last.adopted:
        return clamp(current - 1), "auto_down"
    if last.blocking >= SPEAKING_BLOCKING_DROP:
        return clamp(current - 1), "auto_down"

    window = recent[-2:]
    if (
        len(window) == 2
        and all(session.blocking <= SPEAKING_QUIET_LIMIT for session in window)
        and all(session.adopted == session.repeats for session in window)
        and current < listening
    ):
        return clamp(current + 1), "auto_up"
    return current, "none"
