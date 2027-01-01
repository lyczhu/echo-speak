from datetime import timedelta

import pytest

from app.db.chat_repo import ChatRepo
from app.db.models import Scenario, User
from app.services.chat_service import ChatService


class FakeLLM:
    name = "llm"
    model = "test-model"
    last_usage = None

    def __init__(self, reply="Hey! I don't think we've met. I'm Sam."):
        self.reply = reply
        self.systems: list[str] = []

    def json(self, system, user, schema):
        self.systems.append(system)
        return schema.model_validate({"text": self.reply})

    def stream(self, system, messages, *, temperature=0.7):
        yield self.reply


class FakeTTS:
    name = "tts"
    model = "test-voice"

    def __init__(self, fail=False):
        self.fail = fail
        self.calls: list[tuple[str, float]] = []

    def speak(self, text, *, rate):
        if self.fail:
            from app.adapters.errors import ProviderError

            raise ProviderError("tts", "synth-failed", True, "down")
        self.calls.append((text, rate))
        return b"mp3", "audio/mpeg"


class FakeASR:
    name = "asr"
    model = "test-asr"


@pytest.fixture
def service(db_session):
    db_session.add(User(id="local", listening_level=2, speaking_level=2, profile={}))
    db_session.add(
        Scenario(
            slug="daily.greeting",
            domain="daily",
            title_en="Greetings",
            role_prompt="A neighbour in the hallway.",
            goal="打招呼与自我介绍",
            prompts=[],
            goal_points=[
                {"en": "say hello", "zh": "打招呼"},
                {"en": "introduce yourself", "zh": "自我介绍"},
            ],
        )
    )
    db_session.commit()
    return ChatService(ChatRepo(db_session), FakeASR(), None, FakeTTS(), FakeLLM())


def test_open_roleplay_freezes_the_band_and_the_limits(service):
    got = service.open("roleplay", "daily.greeting")
    assert got["mode"] == "roleplay"
    assert (got["level"], got["vadStopMs"], got["softLimitSec"], got["hardLimitSec"]) == (
        2,
        900,
        180,
        240,
    )
    assert got["scenarioTitleZh"] == "打招呼与自我介绍"
    assert got["challengePoints"] == [
        {"en": "say hello", "zh": "打招呼"},
        {"en": "introduce yourself", "zh": "自我介绍"},
    ]


def test_open_prerenders_the_opening_audio(service):
    got = service.open("roleplay", "daily.greeting")
    assert got["openingAudioUrl"].startswith("/api/tts?text=")
    assert "rate=0.9" in got["openingAudioUrl"]
    assert got["audioUnavailable"] is False


def test_open_degrades_to_text_when_tts_is_down(db_session):
    db_session.add(User(id="local", listening_level=1, speaking_level=1, profile={}))
    db_session.add(
        Scenario(
            slug="daily.greeting",
            domain="daily",
            role_prompt="r",
            goal="g",
            prompts=[],
            goal_points=[],
        )
    )
    db_session.commit()
    service = ChatService(ChatRepo(db_session), FakeASR(), None, FakeTTS(fail=True), FakeLLM())
    got = service.open("roleplay", "daily.greeting")
    assert got["openingAudioUrl"] == ""
    assert got["audioUnavailable"] is True
    assert got["openingText"]


def test_free_chat_has_no_persona_and_a_longer_limit(service):
    got = service.open("free")
    assert got["mode"] == "free"
    assert (got["softLimitSec"], got["hardLimitSec"]) == (300, 300)
    assert got["scenarioSlug"] is None
    assert got["openingText"] == "So, what have you been up to today?"


def test_a_second_roleplay_session_moves_to_another_scene(service, db_session):
    db_session.add(
        Scenario(
            slug="daily.smalltalk",
            domain="daily",
            role_prompt="A colleague by the coffee machine.",
            goal="闲聊",
            prompts=[],
            goal_points=[],
        )
    )
    db_session.commit()
    first = service.open("roleplay")
    second = service.open("roleplay")
    assert first["scenarioSlug"] != second["scenarioSlug"]


def test_free_chat_rotates_its_opening(service):
    first = service.open("free")["openingText"]
    second = service.open("free")["openingText"]
    assert first != second


def test_open_falls_back_to_the_pool_when_a_slug_is_unknown(service):
    with pytest.raises(ValueError, match="unknown scenario"):
        service.open("roleplay", "nope.nope")


def test_open_marks_the_persisted_session(service):
    got = service.open("roleplay", "daily.greeting")
    stored = service.repo.find_chat(got["sessionId"])
    assert stored.ends_at - stored.opened_at == timedelta(seconds=240)
    assert stored.rate == 0.9
    assert got["endsAt"].endswith("Z")


def test_recent_lists_saved_sessions(service):
    first = service.open("roleplay", "daily.greeting")
    second = service.open("free")
    service.repo.update_chat(
        second["sessionId"],
        review_status="ready",
        review_json={"items": [{"done": False}, {"done": True}]},
    )
    got = service.recent()["items"]
    assert [row["sessionId"] for row in got] == [second["sessionId"], first["sessionId"]]
    assert got[1]["scenarioTitleZh"] == "打招呼与自我介绍"
    # The list row shows what is still owed, so an unfinished retake has to be counted.
    assert (got[0]["pendingRetell"], got[0]["reviewStatus"]) == (1, "ready")
    assert got[1]["pendingRetell"] == 0


def test_open_reports_the_goal_points_before_the_first_turn(service):
    got = service.open("roleplay")

    assert got["goalProgress"] == {"done": 0, "total": 2}
    assert got["extended"] is False
