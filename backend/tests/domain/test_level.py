from app.domain.level import ExpressionSession, next_level, next_speaking_level


def test_two_scores_at_or_above_80_raise_the_level():
    assert next_level(2, [85, 90]) == (3, "auto_up")


def test_a_single_good_score_is_not_enough():
    assert next_level(2, [60, 90]) == (2, "none")


def test_a_single_low_score_no_longer_drops():
    assert next_level(2, [10]) == (2, "none")
    assert next_level(2, [90, 10]) == (2, "none")


def test_two_low_scores_in_a_row_drop_the_level():
    assert next_level(2, [10, 20]) == (1, "auto_down")


def test_manual_feedback_applies_immediately():
    assert next_level(2, [], "too_hard") == (1, "manual")
    assert next_level(2, [], "too_easy") == (3, "manual")


def test_levels_stay_inside_one_to_three():
    assert next_level(3, [95, 96])[0] == 3
    assert next_level(1, [], "too_hard")[0] == 1


def test_two_quiet_sessions_with_one_adoption_raise_the_speaking_level():
    recent = [
        ExpressionSession(blocking=0, repeats=1, adopted=1),
        ExpressionSession(blocking=1, repeats=1, adopted=1),
    ]
    assert next_speaking_level(2, recent, listening=3) == (3, "auto_up")


def test_one_quiet_session_is_not_enough_for_a_speaking_upgrade():
    recent = [ExpressionSession(blocking=0, repeats=1, adopted=1)]
    assert next_speaking_level(2, recent, listening=3) == (2, "none")


def test_a_noisy_session_blocks_the_speaking_upgrade():
    recent = [
        ExpressionSession(blocking=2, repeats=1, adopted=1),
        ExpressionSession(blocking=0, repeats=1, adopted=1),
    ]
    assert next_speaking_level(2, recent, listening=3) == (2, "none")


def test_four_blocking_items_in_one_session_drop_the_speaking_level():
    recent = [ExpressionSession(blocking=4, repeats=0, adopted=0)]
    assert next_speaking_level(2, recent, listening=3) == (1, "auto_down")


def test_repeats_without_adoption_drop_the_speaking_level():
    recent = [ExpressionSession(blocking=0, repeats=1, adopted=0)]
    assert next_speaking_level(2, recent, listening=3) == (1, "auto_down")


def test_a_good_answer_without_a_repeat_is_not_a_downgrade():
    # "Every repeat was missed" is a downgrade only when a repeat was actually issued.
    recent = [ExpressionSession(blocking=0, repeats=0, adopted=0)]
    assert next_speaking_level(2, recent, listening=3) == (2, "none")


def test_speaking_levels_stay_inside_one_to_three():
    quiet = [
        ExpressionSession(blocking=0, repeats=1, adopted=1),
        ExpressionSession(blocking=0, repeats=1, adopted=1),
    ]
    assert next_speaking_level(3, quiet, listening=3)[0] == 3
    assert next_speaking_level(1, [ExpressionSession(4, 0, 0)], listening=3)[0] == 1


def test_two_clean_sessions_without_a_repeat_raise_the_speaking_level():
    # No retake was needed, which is not the same as a retake being missed.
    recent = [
        ExpressionSession(blocking=0, repeats=0, adopted=0),
        ExpressionSession(blocking=0, repeats=0, adopted=0),
    ]
    assert next_speaking_level(2, recent, listening=3) == (3, "auto_up")


def test_a_missed_repeat_in_the_window_blocks_the_upgrade():
    recent = [
        ExpressionSession(blocking=0, repeats=1, adopted=0),
        ExpressionSession(blocking=0, repeats=0, adopted=0),
    ]
    # The latest session is clean, but the earlier retake was missed.
    assert next_speaking_level(2, recent, listening=3) == (2, "none")


def test_a_speaking_upgrade_never_passes_the_listening_level():
    quiet = [
        ExpressionSession(blocking=0, repeats=1, adopted=1),
        ExpressionSession(blocking=0, repeats=1, adopted=1),
    ]
    assert next_speaking_level(2, quiet, listening=2) == (2, "none")
    assert next_speaking_level(1, quiet, listening=2) == (2, "auto_up")
