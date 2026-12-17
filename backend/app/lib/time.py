"""Local-day boundaries over timestamps that stay in naive UTC.

Every row keeps UTC so absolute comparisons (due dates, ordering, intervals) are unambiguous. The
two stats about "today" and "this week" are read as calendar days, though, and a calendar day is a
local one: at UTC+8 a UTC midnight would move the learner's day at 08:00 and count yesterday
evening as today.
"""

from datetime import UTC, datetime


def local_day_start_utc() -> datetime:
    """Local midnight, as naive UTC: the shape stored timestamps are compared in."""
    midnight = datetime.now().astimezone().replace(hour=0, minute=0, second=0, microsecond=0)
    return midnight.astimezone(UTC).replace(tzinfo=None)


def to_local(moment: datetime) -> datetime:
    """A stored naive-UTC timestamp in the machine's own timezone."""
    return moment.replace(tzinfo=UTC).astimezone()
