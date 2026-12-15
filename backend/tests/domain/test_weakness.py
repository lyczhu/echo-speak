from app.domain.weakness import normalize_text, phoneme_key, pick_phoneme


def test_normalize_text_lowercases_and_collapses_whitespace():
    assert normalize_text("  Yesterday I   fixed a bug  ") == "yesterday i fixed a bug"


def test_normalize_text_drops_punctuation_including_apostrophes():
    assert normalize_text("Don't, stop.") == "dont stop"


def test_phoneme_key_is_the_word_plus_the_position():
    assert phoneme_key("think", 0) == "think#0"
    assert phoneme_key("Fixed", 1) == "fixed#1"


def test_phoneme_key_carries_no_recognized_phone():
    """Sentence mode reports the recognized phone and word mode echoes the reference, so the
    symbol differs between the two modes while the word and position do not."""
    assert "#" in phoneme_key("kubernetes", 2)
    assert phoneme_key("Kubernetes.", 2) == "kubernetes#2"


def test_pick_phoneme_takes_the_lowest_scoring_phone():
    words = [("think", 71.0, [90.0, 12.0, 40.0]), ("good", 88.0, [70.0, 88.0])]
    assert pick_phoneme(words) == ("think", 1)


def test_pick_phoneme_skips_words_the_learner_missed_entirely():
    """A word under the word threshold is a vocabulary problem, not a mispronounced position."""
    words = [("kubernetes", 16.0, [0.0, 2.0]), ("yesterday", 89.0, [95.0])]
    assert pick_phoneme(words) is None


def test_pick_phoneme_skips_punctuation_only_tokens():
    """SOE returns punctuation as `*` with a negative score, and it normalizes to an empty key."""
    assert pick_phoneme([("*", -1.0, [0.0])]) is None


def test_pick_phoneme_ignores_phones_above_the_threshold():
    assert pick_phoneme([("good", 88.0, [70.0, 88.0])]) is None
