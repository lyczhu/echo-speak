import pytest

from app.db.chat_repo import ChatRepo
from app.db.models import Scenario, User
from app.services.chat_service import ChatService
from tests.helpers.wav import build_wav

AUDIO = build_wav(16000, 0.6, 440)


class StubASR:
    name = "asr"
    model = "asr"

    def __init__(self, text="I am go to the park yesterday", confidence=0.9):
        self.text, self.confidence = text, confidence
        self.calls = 0

    def transcribe(self, audio, *, ext, hotwords=None):
        from app.adapters.types import ASRResult

        self.calls += 1
        return ASRResult(text=self.text, confidence=self.confidence)


class StubLLM:
    name = "llm"
    model = "llm"
    last_usage = None

    def __init__(self, pieces):
        self.pieces, self.prompts = pieces, []

    def stream(self, system, messages, *, temperature=0.7):
        self.prompts.append(system)
        yield from self.pieces


class StubTTS:
    name = "tts"
    model = "voice"

    def __init__(self):
        self.calls: list[tuple[str, float]] = []

    def speak(self, text, *, rate):
        self.calls.append((text, rate))
        return b"mp3", "audio/mpeg"


def build(db_session, *, asr=None, llm=None):
    db_session.add(User(id="local", listening_level=2, speaking_level=2, profile={}))
    db_session.add(
        Scenario(
            slug="daily.greeting",
            domain="daily",
            role_prompt="A neighbour in the hallway.",
            goal="打招呼",
            prompts=[],
            goal_points=[{"en": "say hello", "zh": "打招呼"}],
        )
    )
    db_session.commit()
    llm = llm or StubLLM(["Nice! Which ", "park did you go to?"])
    return ChatService(ChatRepo(db_session), asr or StubASR(), None, StubTTS(), llm)


def events(result):
    return [row["event"] for row in result["events"]]


def replies(result):
    return [row["data"]["text"] for row in result["events"] if row["event"] == "reply"]


def test_a_turn_emits_asr_then_sentences_then_turn_end(db_session):
    service = build(db_session)
    opened = service.open("roleplay", "daily.greeting")
    got = service.submit(
        session_id=opened["sessionId"], audio=AUDIO, ext="wav", duration_ms=600, utterance_id="u1"
    )
    assert events(got)[0] == "asr"
    # The transcript can be corrected from the page, so the event has to name its own turn.
    assert got["events"][0]["data"]["turnId"] == got["turnId"]
    assert replies(got) == ["Nice!", "Which park did you go to?"]
    assert got["events"][-1]["event"] == "turn_end"
    assert got["turnCount"] == 1


def test_each_reply_sentence_carries_its_own_audio_link(db_session):
    service = build(db_session, llm=StubLLM(["First one. ", "Second one."]))
    opened = service.open("roleplay", "daily.greeting")
    got = service.submit(
        session_id=opened["sessionId"], audio=AUDIO, ext="wav", duration_ms=600, utterance_id="u1"
    )
    urls = [row["data"]["audioUrl"] for row in got["events"] if row["event"] == "reply"]
    assert urls == [
        "/api/tts?text=First%20one.&rate=0.9",
        "/api/tts?text=Second%20one.&rate=0.9",
    ]


def test_a_valid_tail_block_becomes_one_hint_event(db_session):
    pieces = [
        "Nice!",
        ' <<hint {"kind":"tense","span":"I am go","sayable_version":"I went to the park '
        'yesterday","reason_zh":"时态不一致","severity":"blocking"}>>',
    ]
    service = build(db_session, llm=StubLLM(pieces))
    opened = service.open("roleplay", "daily.greeting")
    got = service.submit(
        session_id=opened["sessionId"], audio=AUDIO, ext="wav", duration_ms=600, utterance_id="u1"
    )
    hints = [row["data"] for row in got["events"] if row["event"] == "hint"]
    assert hints == [
        {
            "kind": "tense",
            "span": "I am go",
            "sayable": "I went to the park yesterday",
            "reasonZh": "时态不一致",
        }
    ]
    assert not any("<<hint" in text for text in replies(got))


def test_a_noticeable_tail_is_dropped(db_session):
    tail = (
        ' <<hint {"span":"I am go","sayable_version":"I went to the park",'
        '"severity":"noticeable"}>>'
    )
    service = build(db_session, llm=StubLLM(["Nice! ", "See you.", tail]))
    opened = service.open("roleplay", "daily.greeting")
    got = service.submit(
        session_id=opened["sessionId"], audio=AUDIO, ext="wav", duration_ms=600, utterance_id="u1"
    )
    assert "hint" not in events(got)


def test_the_same_span_is_only_hinted_once(db_session):
    tail = (
        ' <<hint {"span":"I am go","sayable_version":"I went to the park yesterday",'
        '"reason_zh":"时态","severity":"blocking"}>>'
    )
    llm = StubLLM(["First. ", tail])
    service = build(db_session, llm=llm)
    opened = service.open("roleplay", "daily.greeting")
    first = service.submit(
        session_id=opened["sessionId"], audio=AUDIO, ext="wav", duration_ms=600, utterance_id="u1"
    )
    assert "hint" in events(first)
    llm.pieces = ["Second. ", tail]
    second = service.submit(
        session_id=opened["sessionId"], audio=AUDIO, ext="wav", duration_ms=600, utterance_id="u2"
    )
    assert "hint" not in events(second)


def test_a_resubmitted_utterance_replays_without_calling_providers(db_session):
    asr = StubASR()
    service = build(db_session, asr=asr)
    opened = service.open("roleplay", "daily.greeting")
    first = service.submit(
        session_id=opened["sessionId"], audio=AUDIO, ext="wav", duration_ms=600, utterance_id="u1"
    )
    again = service.submit(
        session_id=opened["sessionId"], audio=AUDIO, ext="wav", duration_ms=600, utterance_id="u1"
    )
    assert asr.calls == 1
    assert again["turnId"] == first["turnId"]
    assert events(again) == events(first)
    assert replies(again) == replies(first)


def test_low_confidence_does_not_consume_a_turn(db_session):
    service = build(db_session, asr=StubASR(confidence=0.4))
    opened = service.open("roleplay", "daily.greeting")
    got = service.submit(
        session_id=opened["sessionId"], audio=AUDIO, ext="wav", duration_ms=600, utterance_id="u1"
    )
    assert got["finished"] is True
    assert got["turnCount"] == 0
    assert got["events"][0]["data"]["retry"] is True


def test_an_empty_transcript_also_asks_the_learner_to_retry(db_session):
    service = build(db_session, asr=StubASR(text="   ", confidence=0.95))
    opened = service.open("roleplay", "daily.greeting")
    got = service.submit(
        session_id=opened["sessionId"], audio=AUDIO, ext="wav", duration_ms=600, utterance_id="u1"
    )
    assert (got["finished"], got["turnCount"]) == (True, 0)
    assert got["events"][0]["data"]["retry"] is True


def test_an_unknown_confidence_never_triggers_the_retry_path(db_session):
    service = build(db_session, asr=StubASR(confidence=None))
    opened = service.open("roleplay", "daily.greeting")
    got = service.submit(
        session_id=opened["sessionId"], audio=AUDIO, ext="wav", duration_ms=600, utterance_id="u1"
    )
    assert got["finished"] is False


def test_an_empty_take_is_rejected_before_the_provider(db_session):
    asr = StubASR()
    service = build(db_session, asr=asr)
    opened = service.open("roleplay", "daily.greeting")
    with pytest.raises(ValueError, match="没有录到声音"):
        service.submit(
            session_id=opened["sessionId"],
            audio=b"tiny",
            ext="wav",
            duration_ms=10,
            utterance_id="u1",
        )
    assert asr.calls == 0


def test_a_llm_failure_keeps_the_flow_with_one_generic_follow_up(db_session):
    class DeadLLM:
        name = "llm"
        model = "llm"
        last_usage = None

        def stream(self, system, messages, *, temperature=0.7):
            from app.adapters.errors import ProviderError

            raise ProviderError("llm", "503", True, "down")
            yield ""  # pragma: no cover - makes this a generator so the raise happens on iteration

    service = build(db_session, llm=DeadLLM())
    opened = service.open("roleplay", "daily.greeting")
    got = service.submit(
        session_id=opened["sessionId"], audio=AUDIO, ext="wav", duration_ms=600, utterance_id="u1"
    )
    assert replies(got) == ["Sorry, can you say that again?"]


def test_the_context_keeps_six_rounds_and_digests_the_rest(db_session):
    llm = StubLLM(["Nice one."])
    service = build(db_session, llm=llm)
    opened = service.open("roleplay", "daily.greeting")
    for index in range(8):
        service.submit(
            session_id=opened["sessionId"],
            audio=AUDIO,
            ext="wav",
            duration_ms=600,
            utterance_id=f"u{index}",
        )
    assert "U: " in llm.prompts[-1]


def test_interrupting_marks_the_ai_turn_and_keeps_its_text(db_session):
    service = build(db_session)
    opened = service.open("roleplay", "daily.greeting")
    service.submit(
        session_id=opened["sessionId"], audio=AUDIO, ext="wav", duration_ms=600, utterance_id="u1"
    )
    got = service.mark_interrupted(opened["sessionId"])
    turns = service.repo.chat_turns(opened["sessionId"])
    assert turns[-1].role == "ai"
    assert turns[-1].interrupted is True
    assert got["transcript"] == "Nice! Which park did you go to?"


def test_the_pace_and_duration_are_accumulated(db_session):
    service = build(db_session)
    opened = service.open("roleplay", "daily.greeting")
    service.submit(
        session_id=opened["sessionId"], audio=AUDIO, ext="wav", duration_ms=2400, utterance_id="u1"
    )
    stored = service.repo.find_chat(opened["sessionId"])
    assert stored.spoken_ms == 2400


def test_turn_end_reports_the_goal_points_reached(db_session):
    service = build(db_session)
    opened = service.open("roleplay", "daily.greeting")

    got = service.submit(
        session_id=opened["sessionId"], audio=AUDIO, ext="wav", duration_ms=600, utterance_id="u1"
    )

    turn_end = next(row for row in got["events"] if row["event"] == "turn_end")
    # This sentence never says the point's key word, so nothing is covered yet.
    assert turn_end["data"]["goalProgress"] == {"done": 0, "total": 1}


def test_a_covered_goal_point_counts_immediately(db_session):
    service = build(db_session, asr=StubASR(text="Hello, I am Sam."))
    opened = service.open("roleplay", "daily.greeting")

    got = service.submit(
        session_id=opened["sessionId"], audio=AUDIO, ext="wav", duration_ms=600, utterance_id="u2"
    )

    turn_end = next(row for row in got["events"] if row["event"] == "turn_end")
    assert turn_end["data"]["goalProgress"] == {"done": 1, "total": 1}
