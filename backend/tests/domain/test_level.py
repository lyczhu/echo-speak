from app.domain.level import next_level


def test_two_scores_at_or_above_80_raise_the_level():
    assert next_level(2, [85, 90]) == (3, "auto_up")


def test_a_single_good_score_is_not_enough():
    assert next_level(2, [60, 90]) == (2, "none")


def test_manual_feedback_applies_immediately():
    assert next_level(2, [], "too_hard") == (1, "manual")
    assert next_level(2, [], "too_easy") == (3, "manual")


def test_levels_stay_inside_one_to_three():
    assert next_level(3, [95, 96])[0] == 3
    assert next_level(1, [], "too_hard")[0] == 1
