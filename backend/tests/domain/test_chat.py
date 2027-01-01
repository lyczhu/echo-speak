import pytest

from app.domain.chat import (
    ReplyStream,
    accept_hint,
    chat_config,
    closing_line,
    digest,
    extended_limits,
    goal_progress,
    limits_for,
    parse_hint_tail,
    pick_review_items,
    session_stats,
    turn_timeline,
)


def test_config_matches_the_band_table():
    assert chat_config(1) == {"vadStopMs": 1200, "rate": 0.75, "maxWords": 10}
    assert chat_config(2) == {"vadStopMs": 900, "rate": 0.9, "maxWords": 16}
    assert chat_config(3) == {"vadStopMs": 700, "rate": 1.0, "maxWords": 20}
    with pytest.raises(KeyError):
        chat_config(4)


def test_config_is_a_copy():
    got = chat_config(2)
    got["rate"] = 9.9
    assert chat_config(2)["rate"] == 0.9


def test_limits_per_mode():
    assert limits_for("roleplay") == (180, 240)
    assert limits_for("free") == (300, 300)


def test_reply_stream_emits_only_complete_sentences():
    stream = ReplyStream()
    assert stream.feed("Nice trip. Where did") == ["Nice trip."]
    assert stream.feed(" you go? It was") == ["Where did you go?"]
    assert stream.finish() == ("It was", None)
    # body() keeps every spoken piece including the trailing fragment: that is what the turn stores.
    assert stream.body() == "Nice trip. Where did you go? It was"


def test_reply_stream_never_emits_a_lone_interjection():
    stream = ReplyStream()
    assert stream.feed("Great! ! Keep going") == ["Great!"]
    assert stream.finish() == ("Keep going", None)


def test_reply_stream_strips_a_tail_split_across_pieces():
    stream = ReplyStream()
    assert stream.feed("Go on.") == ["Go on."]
    stream.feed(
        ' <<hint {"kind":"grammar","span":"I am go","sayable_version":"I went to the park",'
        ' "reason_zh":"时态","severity":"blocking"}>>'
    )
    body, hint = stream.finish()
    assert body == ""
    assert hint["span"] == "I am go"
    assert stream.body() == "Go on."


def test_tail_is_not_emitted_as_a_sentence():
    stream = ReplyStream()
    out = stream.feed(
        'Hi there. <<hint {"kind":"tense","span":"x","sayable_version":"y","reason_zh":"z",'
        '"severity":"blocking"}>>'
    )
    assert out == ["Hi there."]
    assert stream.finish() == (
        "",
        {
            "kind": "tense",
            "span": "x",
            "sayable_version": "y",
            "reason_zh": "z",
            "severity": "blocking",
        },
    )


def test_reply_stream_never_splits_inside_a_number():
    stream = ReplyStream()
    assert stream.feed("It takes 3.") == []
    assert stream.feed("5 hours. Nice") == ["It takes 3.5 hours."]


def test_reply_stream_never_voices_a_marker_that_never_closes():
    stream = ReplyStream()
    out = stream.feed('Nice talk. <<hint {"kind":"grammar","span":"Nice tal')
    assert out == ["Nice talk."]
    body, hint = stream.finish()
    assert (body, hint) == ("", None)
    assert stream.body() == "Nice talk."


def test_parse_hint_tail_without_a_marker():
    assert parse_hint_tail("Just a sentence.") == ("Just a sentence.", None)


def test_parse_hint_tail_strips_the_marker_even_when_unreadable():
    body, hint = parse_hint_tail("Hello. <<hint not json>>")
    assert body == "Hello."
    assert hint is None


def make_hint(**override):
    base = {
        "kind": "grammar",
        "span": "I am go",
        "sayable_version": "I went to the park yesterday",
        "reason_zh": "时态不一致",
        "severity": "blocking",
    }
    return {**base, **override}


def test_accept_hint_keeps_a_valid_blocking_item():
    got = accept_hint(make_hint(), "I am go to the park yesterday", set(), max_len_ratio=1.3)
    assert got == {
        "kind": "grammar",
        "span": "I am go",
        "sayable": "I went to the park yesterday",
        "reasonZh": "时态不一致",
    }


def test_accept_hint_matches_the_span_case_insensitively():
    hint = make_hint(span="i AM go")
    assert accept_hint(hint, "I Am Go home", set(), max_len_ratio=1.3) is not None


def test_accept_hint_caps_the_length_at_the_learner_band():
    # 7 spoken words -> 10 suggested words is 1.43x: too far for Lv2, allowed for Lv3.
    hint = make_hint(sayable_version="I went to the big park with my brother yesterday")
    transcript = "I am go to the park yesterday"
    assert accept_hint(hint, transcript, set(), max_len_ratio=1.3) is None
    assert accept_hint(hint, transcript, set(), max_len_ratio=1.5) is not None


def test_accept_hint_gives_a_minimal_fix_two_words_of_room():
    # 1.4x on a short sentence, but only two added words: the same grace the coach applies.
    hint = make_hint(sayable_version="I am going to the park today")
    assert accept_hint(hint, "I am go to park", set(), max_len_ratio=1.2) is not None


@pytest.mark.parametrize(
    "hint",
    [
        None,
        "not a dict",
        make_hint(severity="noticeable"),
        make_hint(span="not in the transcript"),
        make_hint(span=""),
        make_hint(sayable_version="I am go to the park yesterday"),
        make_hint(sayable_version="went"),
        make_hint(reason_zh=""),
        make_hint(reason_zh="字" * 41),
        make_hint(**{"sayable_version": "x " * 40}),
    ],
)
def test_accept_hint_drops_any_broken_item(hint):
    transcript = "I am go to the park yesterday"
    assert accept_hint(hint, transcript, set(), max_len_ratio=1.3) is None


def test_accept_hint_drops_a_span_already_shown_this_session():
    transcript = "I am go to the park yesterday"
    got = accept_hint(make_hint(), transcript, {"I AM GO"}, max_len_ratio=1.3)
    assert got is None


def test_goal_progress_matches_content_words_not_wording():
    points = [
        {"en": "went to the big park yesterday", "zh": "聊公园"},
        {"en": "had fun", "zh": "说开心"},
    ]
    got = goal_progress(points, ["I went to a big park yesterday. It was fun!"])
    assert got == [True, True]


def test_goal_progress_reports_a_missing_point():
    points = [{"en": "talk about the weather", "zh": "聊天气"}]
    assert goal_progress(points, ["I moved in last week."]) == [False]


def test_goal_progress_accepts_a_different_wording():
    # A seed point names key words, not a sentence: one of them coming back is the signal.
    points = [{"en": "the result or outcome", "zh": "说明结果"}]
    assert goal_progress(points, ["The result was fine."]) == [True]


def test_goal_progress_cannot_reach_a_point_without_content_words():
    assert goal_progress([{"en": "how are you", "zh": "问近况"}], ["how are you today"]) == [False]


def test_goal_progress_is_empty_without_points():
    assert goal_progress([], ["anything at all"]) == []


def test_digest_truncates_and_labels_speakers():
    turns = [("user", "I went to the park"), ("ai", "Nice! Which park?")] * 4
    got = digest(turns, limit=60)
    assert got.startswith("U: I went")
    assert len(got) <= 60


def test_closing_line_counts_the_reached_points():
    assert closing_line(2, 3) == "So, two of three things covered. Nice talking to you!"
    assert closing_line(0, 0) == "Nice talking to you. See you around!"


def test_review_items_drop_polish_and_keep_blocking():
    turns = [
        {
            "idx": 1,
            "transcript": "I am go home late",
            "errors": [
                {
                    "severity": "polish",
                    "span": "late",
                    "sayable_version": "I got home after midnight on the bus",
                    "reason_zh": "更地道",
                },
                {
                    "severity": "blocking",
                    "span": "I am go",
                    "sayable_version": "I went home late yesterday",
                    "reason_zh": "时态不一致",
                },
            ],
        }
    ]
    got = pick_review_items(turns, recurring=[], limit=3)
    assert [item["span"] for item in got] == ["I am go"]
    assert got[0]["turnIdx"] == 1
    assert got[0]["done"] is False


def test_review_items_put_recurring_weakness_before_noticeable():
    turns = [
        {
            "idx": 1,
            "transcript": "a",
            "errors": [
                {
                    "severity": "noticeable",
                    "span": "a",
                    "sayable_version": "I will call you back later",
                    "reason_zh": "搭配",
                }
            ],
        },
        {
            "idx": 3,
            "transcript": "b",
            "errors": [
                {
                    "severity": "noticeable",
                    "span": "b",
                    "sayable_version": "She is used to working late",
                    "reason_zh": "搭配",
                }
            ],
        },
    ]
    recurring = [{"key": "she is used to working late", "count": 3}]
    got = pick_review_items(turns, recurring=recurring, limit=1)
    assert got[0]["span"] == "b"


def test_review_items_need_a_speakable_target():
    turns = [
        {
            "idx": 1,
            "transcript": "x",
            "errors": [
                {"severity": "blocking", "span": "x", "sayable_version": "went", "reason_zh": "r"}
            ],
        }
    ]
    assert pick_review_items(turns, recurring=[], limit=3) == []


def test_session_stats_counts_speaking_not_scoring():
    session = {"turn_count": 3, "spoken_ms": 9000}
    turns = [
        {"role": "user", "transcript": "I went to the park"},
        {"role": "user", "transcript": "with my brother"},
        {"role": "user", "transcript": "it was fun"},
        {"role": "ai", "reply": "Nice!"},
    ]
    got = session_stats(session, turns, blocking=2)
    assert got == {"turns": 3, "spokenSec": 9, "wordsPerTurn": 3.7, "blocking": 2}


def test_an_extension_adds_time_to_both_limits():
    assert extended_limits("roleplay", 180, 240) == (300, 360)
    # Free chat gains three minutes on both, because its soft limit is also its stop.
    assert extended_limits("free", 300, 300) == (480, 480)


def test_the_timeline_marks_blocking_and_goal_turns():
    points = [{"en": "your weekend plan", "zh": "说周末安排"}]
    turns = [
        {"idx": 1, "transcript": "I went to the park.", "errors": []},
        {
            "idx": 3,
            "transcript": "My weekend plan is hiking.",
            "errors": [{"severity": "blocking"}],
        },
    ]

    assert turn_timeline(turns, points) == [
        {"idx": 1, "blocking": False, "goal": False},
        {"idx": 3, "blocking": True, "goal": True},
    ]


def test_a_polish_version_rides_along_with_the_review_item():
    turns = [
        {
            "idx": 1,
            "errors": [
                {
                    "severity": "noticeable",
                    "span": "What do you want to eat.",
                    "sayable_version": "What do you want to eat?",
                    "advanced_version": "What would you like to eat?",
                    "reason_zh": "问句要用问号",
                }
            ],
        }
    ]

    got = pick_review_items(turns, [])

    assert got[0]["advanced"] == "What would you like to eat?"
