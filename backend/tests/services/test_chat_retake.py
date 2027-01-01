import pytest

from app.adapters.types import ASRResult, SentenceAssessment
from app.db.chat_repo import ChatRepo
from app.db.models import Scenario, User, naive_utcnow
from app.services.chat_service import RETAKE_PASS_SCORE, ChatService
from tests.helpers.wav import build_wav

AUDIO = build_wav(16000, 0.8, 440)
SAYABLE = "I went to the park yesterday"


class StubASR:
    name = "asr"
    model = "asr"

    def __init__(self, text):
        self.text = text

    def transcribe(self, audio, *, ext, hotwords=None):
        return ASRResult(text=self.text, confidence=0.95)


class StubAssessment:
    name = "soe"
    model = "sentence"

    def __init__(self, overall):
        self.overall = overall
        self.refs = []

    def assess_sentence(self, pcm, ref_text):
        self.refs.append(ref_text)
        return SentenceAssessment(overall=self.overall, words=[])


def build(db_session, *, transcript=SAYABLE, overall=RETAKE_PASS_SCORE):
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
    repo = ChatRepo(db_session)
    session = repo.open_chat(
        mode="roleplay",
        scenario_slug="daily.greeting",
        level=2,
        rate=0.9,
        goal_points=[],
        soft_limit_sec=180,
        hard_limit_sec=240,
        ends_at=naive_utcnow(),
    )
    repo.update_chat(
        session.id,
        review_status="ready",
        review_json={
            "items": [
                {
                    "span": "I am go",
                    "sayable": SAYABLE,
                    "reasonZh": "时态",
                    "severity": "blocking",
                    "turnIdx": 1,
                    "done": False,
                }
            ]
        },
    )
    service = ChatService(repo, StubASR(transcript), StubAssessment(overall), None, None)
    return service, session.id


def test_a_clean_retake_earns_a_chunk_and_marks_the_item_done(db_session):
    service, session_id = build(db_session)
    got = service.retake(
        session_id=session_id, item_index=0, audio=AUDIO, ext="wav", duration_ms=800
    )
    assert got["passed"] is True
    assert got["item"]["done"] is True
    chunk = service.repo.chunk_by_text(SAYABLE)
    assert chunk is not None and chunk.scenario_slug == "daily.greeting"


def test_the_assessment_is_scored_against_the_proposed_sentence(db_session):
    service, session_id = build(db_session)
    service.retake(session_id=session_id, item_index=0, audio=AUDIO, ext="wav", duration_ms=800)
    assert service.assessment.refs == [SAYABLE]


def test_a_missed_retake_moves_nothing(db_session):
    service, session_id = build(db_session, transcript="I go park")
    got = service.retake(
        session_id=session_id, item_index=0, audio=AUDIO, ext="wav", duration_ms=800
    )
    assert got["passed"] is False
    assert got["retellOk"] is False
    assert got["item"]["done"] is False
    assert service.repo.chunk_by_text(SAYABLE) is None


def test_a_low_score_is_not_a_pass_even_with_the_right_words(db_session):
    service, session_id = build(db_session, overall=60)
    got = service.retake(
        session_id=session_id, item_index=0, audio=AUDIO, ext="wav", duration_ms=800
    )
    assert got["passed"] is False
    assert got["score"] == 60


def test_a_provider_outage_reports_unavailable_instead_of_failing(db_session):
    service, session_id = build(db_session)

    def boom(pcm, ref_text):
        from app.adapters.errors import ProviderError

        raise ProviderError("soe", "500", True, "down")

    service.assessment.assess_sentence = boom
    got = service.retake(
        session_id=session_id, item_index=0, audio=AUDIO, ext="wav", duration_ms=800
    )
    assert got["audioUnavailable"] is True
    assert got["passed"] is False


def test_an_unknown_item_index_is_rejected(db_session):
    service, session_id = build(db_session)
    with pytest.raises(ValueError, match="unknown retake item"):
        service.retake(session_id=session_id, item_index=5, audio=AUDIO, ext="wav", duration_ms=800)


def test_an_empty_take_is_rejected(db_session):
    service, session_id = build(db_session)
    with pytest.raises(ValueError, match="没有录到声音"):
        service.retake(
            session_id=session_id, item_index=0, audio=b"tiny", ext="wav", duration_ms=10
        )


def test_a_passed_retake_lands_in_the_chunk_list(db_session):
    service, session_id = build(db_session)
    service.retake(session_id=session_id, item_index=0, audio=AUDIO, ext="wav", duration_ms=800)

    stored = service.repo.find_chat(session_id)
    assert stored.review_json["chunks"] == [SAYABLE]
