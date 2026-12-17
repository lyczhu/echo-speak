from app.domain.coach import COACH_PROMPT_VERSION, LEVEL_PROFILES, FeedbackDraft, enforce_level


def test_drops_a_rewrite_longer_than_the_level_allows():
    item = FeedbackDraft(
        type="grammar",
        severity="blocking",
        span="think",
        sayable_version="Well, in my personal opinion, I would say that this is quite fine indeed.",
        advanced_version="",
        reason_zh="太长",
        level_tag="i",
    )
    problems = enforce_level("I think so.", item, LEVEL_PROFILES[1])
    assert any(p.startswith("length") for p in problems)


def test_flags_words_outside_the_common_list():
    item = FeedbackDraft(
        type="chunk",
        severity="noticeable",
        span="think",
        sayable_version="I reckon so.",
        advanced_version="",
        reason_zh="超纲",
        level_tag="i+1",
    )
    problems = enforce_level("I think so.", item, LEVEL_PROFILES[1])
    assert any("reckon" in p for p in problems)


def test_accepts_a_compliant_rewrite():
    item = FeedbackDraft(
        type="chunk",
        severity="blocking",
        span="good",
        sayable_version="I think it is good.",
        advanced_version="",
        reason_zh="表达自然",
        level_tag="i",
    )
    assert enforce_level("I think it is good.", item, LEVEL_PROFILES[2]) == []
    assert COACH_PROMPT_VERSION == "coach-v4"
