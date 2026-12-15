from datetime import datetime

from app.domain.sm2 import Sm2State, review

FRESH = Sm2State(ef=2.5, interval=0, reps=0, lapses=0, due_at=datetime(2026, 1, 1))


def test_first_correct_recall_schedules_one_day_out():
    nxt = review(FRESH, 5, now=datetime(2026, 1, 1))
    assert (nxt.reps, nxt.interval, round(nxt.ef, 2)) == (1, 1, 2.6)
    assert nxt.due_at.date().isoformat() == "2026-01-02"


def test_second_and_third_recalls_expand():
    second = review(review(FRESH, 5), 5)
    assert second.interval == 6
    assert review(second, 5).interval == 16


def test_failure_resets_reps_and_counts_a_lapse():
    failed = review(Sm2State(2.8, 20, 4, 0, datetime(2026, 1, 1)), 2)
    assert (failed.reps, failed.interval, failed.lapses) == (0, 1, 1)


def test_ease_never_drops_below_floor():
    state = FRESH
    for _ in range(6):
        state = review(state, 0)
    assert state.ef == 1.3
