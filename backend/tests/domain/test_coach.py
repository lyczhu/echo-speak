from app.domain.coach import (
    COACH_PROMPT_VERSION,
    LEVEL_PROFILES,
    FeedbackDraft,
    analyze_turn,
    build_system_prompt,
    enforce_level,
)
from app.domain.weakness import WeaknessHint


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
    assert COACH_PROMPT_VERSION == "coach-v5"


class GrammarLLM:
    name, model = "fake", "m"

    def json(self, system, user, schema):
        return schema(
            items=[
                FeedbackDraft(
                    type="grammar",
                    severity="noticeable",
                    span="good",
                    sayable_version="I think it is good.",
                    reason_zh="形式",
                    level_tag="i",
                )
            ]
        )


def test_the_prompt_names_a_recurring_weakness():
    prompt = build_system_prompt(2, [WeaknessHint("missing_chunk", "i think it is fine", 4)])
    assert "i think it is fine (4 times)" in prompt


def test_phoneme_weaknesses_stay_out_of_the_prompt():
    prompt = build_system_prompt(2, [WeaknessHint("phoneme", "think#0", 5)])
    assert "think#0" not in prompt


def test_a_recurring_missing_chunk_replaces_the_noticeable_item():
    kept = analyze_turn(
        "I think it is good.",
        2,
        GrammarLLM(),
        weaknesses=[WeaknessHint("missing_chunk", "i think it is fine", 4)],
    )
    assert [(item.type, item.severity, item.sayable_version) for item in kept] == [
        ("chunk", "noticeable", "I think it is fine")
    ]


def test_saying_the_weakness_phrase_is_not_worth_repeating_it():
    kept = analyze_turn(
        "I think it is fine.",
        2,
        GrammarLLM(),
        weaknesses=[WeaknessHint("missing_chunk", "i think it is fine", 4)],
    )
    assert [item.type for item in kept] == ["grammar"]
