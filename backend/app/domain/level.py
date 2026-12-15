from typing import Literal, cast

Level = Literal[1, 2, 3]
Reason = Literal["manual", "auto_up", "auto_down", "none"]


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
    # A session that mostly failed to understand is a downgrade, even if the previous one was fine.
    if last_two and last_two[-1] < 50:
        return clamp(current - 1), "auto_down"
    if len(last_two) == 2 and all(score >= 80 for score in last_two) and current < 3:
        return clamp(current + 1), "auto_up"
    return current, "none"
