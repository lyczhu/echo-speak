import pytest

from app.adapters.errors import ProviderError
from app.db.chat_repo import ChatRepo
from app.db.models import Scenario, User
from app.services.chat_service import ChatService


class StubLLM:
    name = "llm"
    model = "llm"
    last_usage = None

    def __init__(self, zh="我去了公园。"):
        self.zh = zh
        self.calls = 0

    def json(self, system, user, schema):
        self.calls += 1
        return schema.model_validate({"zh": self.zh})


class StubTTS:
    def speak(self, text, *, rate):
        return b"mp3", "audio/mpeg"


class FlakyASR:
    """The vendor answers 400 when it cannot make words out of the clip."""

    name = "asr"
    model = "asr"

    def __init__(self, code="400"):
        self.code = code

    def transcribe(self, audio, *, ext, hotwords=None):
        raise ProviderError("asr", self.code, False, "no speech")


def build(db_session, asr=None, llm=None):
    db_session.add(User(id="local", listening_level=2, speaking_level=2, profile={}))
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
    service = ChatService(
        ChatRepo(db_session), asr or FlakyASR(), None, StubTTS(), llm or StubLLM()
    )
    return service, service.open("free")["sessionId"]


def test_a_take_the_vendor_cannot_read_asks_for_another_one(db_session):
    service, session_id = build(db_session)
    got = service.submit(
        session_id=session_id,
        audio=b"x" * 4096,
        ext="webm",
        duration_ms=1500,
        utterance_id="u1",
    )
    assert got["finished"] is True
    assert got["turnCount"] == 0
    assert got["events"][0]["data"]["retry"] is True


def test_a_bad_key_is_still_a_service_failure(db_session):
    # Anything other than the vendor's "cannot understand this audio" must stay a 503, or a
    # misconfigured key would look like the learner mumbling.
    service, session_id = build(db_session, asr=FlakyASR(code="401"))
    with pytest.raises(ProviderError):
        service.submit(
            session_id=session_id,
            audio=b"x" * 4096,
            ext="webm",
            duration_ms=1500,
            utterance_id="u1",
        )


def test_translate_returns_chinese_and_only_calls_once(db_session):
    from app.services import chat_service

    chat_service._TRANSLATIONS.clear()
    llm = StubLLM("我去了公园。")
    service, _session_id = build(db_session, llm=llm)
    assert service.translate("I went to the park.") == {"zh": "我去了公园。"}
    assert service.translate("I went to the park.") == {"zh": "我去了公园。"}
    assert llm.calls == 1


def test_translate_rejects_an_empty_sentence(db_session):
    service, _session_id = build(db_session)
    with pytest.raises(ValueError, match="没有可翻译的句子"):
        service.translate("   ")
