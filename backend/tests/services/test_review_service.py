from datetime import timedelta
from urllib.parse import quote

import pytest
from sqlalchemy import select

from app.adapters.errors import ProviderError
from app.adapters.types import ASRResult, Phoneme, SentenceAssessment, WordAssessment
from app.db.models import Chunk, Turn, naive_utcnow
from app.db.repo import Repo
from app.domain.drill import SPEED_BY_LEVEL
from app.lib.audio import EMPTY_TAKE
from app.services.review_service import ReviewService
from tests.helpers.wav import build_wav

CHUNK_TEXT = "I went to the office yesterday."
# Anything below the empty-recording threshold is rejected before a provider is called.
FAKE_AUDIO = b"x" * 2048
REAL_WAV = build_wav(16000, 0.2, 300)
SILENT_WAV = build_wav(16000, 0.3, 0)


class FakeASR:
    name, model = "fake-asr", "m"

    def transcribe(self, audio, *, ext, hotwords=None):
        return ASRResult(text=CHUNK_TEXT)


class EchoASR(FakeASR):
    def __init__(self, text: str) -> None:
        self.text = text

    def transcribe(self, audio, *, ext, hotwords=None):
        return ASRResult(text=self.text)


class FailingASR(FakeASR):
    def transcribe(self, audio, *, ext, hotwords=None):
        raise ProviderError("asr", "400", False, "{}")


class FakeAssessment:
    name, model = "fake-soe", "m"

    def __init__(self, phone_score: int = 12) -> None:
        self.phone_score = phone_score

    def assess_sentence(self, pcm, ref_text):
        return SentenceAssessment(
            overall=72,
            words=[
                WordAssessment(
                    word="went",
                    score=71,
                    phonemes=[Phoneme(expected="w", actual="w", score=self.phone_score)],
                )
            ],
        )


class FakeTTS:
    name, model = "fake-tts", "m"

    def __init__(self) -> None:
        self.calls: list[tuple[str, float]] = []

    def speak(self, text, *, rate):
        self.calls.append((text, rate))
        return b"fake-mp3", "audio/mpeg"


def build_service(db_session, *, asr=None, assessment=None, tts=None) -> ReviewService:
    return ReviewService(
        Repo(db_session),
        asr or EchoASR(CHUNK_TEXT),
        assessment or FakeAssessment(),
        tts or FakeTTS(),
    )


def seed_chunk(db_session) -> Chunk:
    Repo(db_session).upsert_chunk(text_en=CHUNK_TEXT, intent_zh="重说通过")
    return Repo(db_session).due_chunks()[0]


def submit_full(service, **kwargs):
    """Submit plus the background stage, refreshed into the shape the route eventually serves."""
    result = ReviewService.submit_turn(service, **kwargs)
    if result["analyzePending"]:
        service.complete_review(result["turnId"])
        turn = service.repo.find_turn(result["turnId"])
        result["feedback"] = [
            {"type": row.type, "reasonZh": row.reason_zh}
            for row in service.repo.feedback_of_turn(turn.id)
        ]
        result["assessmentSkipped"] = turn.assessment is None
        result["remaining"] = len(service.repo.due_chunks())
        result["analyzePending"] = False
    return result


def test_the_queue_is_empty_when_nothing_is_due(db_session):
    service = build_service(db_session)
    assert service.next_chunk() == {"done": True, "remaining": 0}


def test_the_oldest_due_chunk_is_served_with_a_warmed_clip(db_session):
    repo = Repo(db_session)
    # Listening 3 vs speaking 2: the clip must follow the listening axis, not the speaking one.
    repo.mark_onboarded(3)
    now = naive_utcnow()
    repo.upsert_chunk(text_en="Later.", intent_zh="重说通过", due_at=now)
    repo.upsert_chunk(text_en=CHUNK_TEXT, intent_zh="重说通过", due_at=now - timedelta(minutes=5))
    tts = FakeTTS()
    service = build_service(db_session, tts=tts)

    task = service.next_chunk()
    assert task["done"] is False
    assert task["textEn"] == CHUNK_TEXT
    assert task["remaining"] == 2
    rate = SPEED_BY_LEVEL[repo.ensure_user().listening_level]
    assert tts.calls == [(CHUNK_TEXT, rate)]
    assert task["audioUrl"] == f"/api/tts?text={quote(CHUNK_TEXT)}&rate={rate}"


def test_a_clean_review_moves_the_chunk_out_a_day(db_session):
    seed_chunk(db_session)
    service = build_service(db_session)
    chunk_id = service.next_chunk()["chunkId"]

    result = submit_full(service, chunk_id=chunk_id, audio=REAL_WAV, ext="wav", duration_ms=4000)
    assert result["retellOk"] is True
    assert result["remaining"] == 0
    row = db_session.get(Chunk, chunk_id)
    assert (row.reps, row.interval, row.lapses) == (1, 1, 0)
    # The take is kept, but as a review turn under a review session.
    turn = db_session.scalar(select(Turn).where(Turn.target_text == CHUNK_TEXT))
    assert turn is not None
    assert turn.kind == "chunk_review"
    assert turn.retell_ok is True


def test_a_missed_review_brings_the_chunk_back(db_session):
    seed_chunk(db_session)
    service = build_service(
        db_session,
        asr=EchoASR("completely different words here"),
        assessment=FakeAssessment(phone_score=90),
    )
    chunk_id = service.next_chunk()["chunkId"]

    result = submit_full(service, chunk_id=chunk_id, audio=REAL_WAV, ext="wav", duration_ms=4000)
    assert result["retellOk"] is False
    assert [item["type"] for item in result["feedback"]] == ["fluency"]
    row = db_session.get(Chunk, chunk_id)
    assert (row.reps, row.lapses) == (0, 1)


def test_a_review_take_must_say_every_content_word(db_session):
    seed_chunk(db_session)
    # went / office match but yesterday -> today changes the meaning: a verbatim recall must fail
    # even though two of three content words are present.
    service = build_service(db_session, asr=EchoASR("I went to the office today."))
    chunk_id = service.next_chunk()["chunkId"]

    result = submit_full(service, chunk_id=chunk_id, audio=REAL_WAV, ext="wav", duration_ms=4000)
    assert result["retellOk"] is False


def test_a_misread_phrase_keeps_the_pass_but_names_the_phone(db_session):
    seed_chunk(db_session)
    service = build_service(db_session, assessment=FakeAssessment(phone_score=12))
    chunk_id = service.next_chunk()["chunkId"]

    result = submit_full(service, chunk_id=chunk_id, audio=REAL_WAV, ext="wav", duration_ms=4000)
    assert result["retellOk"] is True
    assert result["feedback"][0]["type"] == "pronunciation"
    row = db_session.get(Chunk, chunk_id)
    # Recall still counts, so the interval grows; a misread phone only costs a little ease.
    assert row.reps == 1
    assert row.due_at > naive_utcnow()
    weak = Repo(db_session).list_weakness()
    assert [(item.kind, item.key, item.evidence_count) for item in weak] == [
        ("phoneme", "went#0", 1)
    ]


def test_a_clean_phone_leaves_no_pronunciation_item(db_session):
    seed_chunk(db_session)
    service = build_service(db_session, assessment=FakeAssessment(phone_score=90))
    chunk_id = service.next_chunk()["chunkId"]

    result = submit_full(service, chunk_id=chunk_id, audio=REAL_WAV, ext="wav", duration_ms=4000)
    assert result["feedback"] == []
    # A fresh chunk starts at 2.50 ease; a clean take must not collapse it to the floor.
    assert db_session.get(Chunk, chunk_id).ef == 250


def test_a_silent_take_is_rejected_before_the_assessment(db_session):
    seed_chunk(db_session)
    service = build_service(db_session, asr=FailingASR())
    chunk_id = service.next_chunk()["chunkId"]

    with pytest.raises(ValueError, match=EMPTY_TAKE):
        submit_full(service, chunk_id=chunk_id, audio=SILENT_WAV, ext="wav", duration_ms=2000)


def test_an_unknown_chunk_is_rejected(db_session):
    service = build_service(db_session)
    with pytest.raises(ValueError, match="unknown chunk"):
        submit_full(service, chunk_id="nope", audio=FAKE_AUDIO, ext="wav", duration_ms=300)


class FailingAssessment(FakeAssessment):
    def assess_sentence(self, pcm, ref_text):
        raise ProviderError("assessment", "500", True, "down")


class FailingTTS(FakeTTS):
    def speak(self, text, *, rate):
        raise ProviderError("tts", "500", True, "down")


def test_an_assessment_outage_keeps_recall_but_marks_it_unscored(db_session):
    seed_chunk(db_session)
    service = build_service(db_session, assessment=FailingAssessment())
    chunk_id = service.next_chunk()["chunkId"]

    result = submit_full(service, chunk_id=chunk_id, audio=REAL_WAV, ext="wav", duration_ms=4000)
    assert result["assessmentSkipped"] is True
    assert result["retellOk"] is True
    assert result["feedback"] == []
    row = db_session.get(Chunk, chunk_id)
    # Recall still counts, but an unscored take is not the clean 4 that a good phone earns.
    assert (row.reps, row.ef) == (1, 236)


def test_a_tts_outage_serves_the_sentence_as_text(db_session):
    seed_chunk(db_session)
    service = build_service(db_session, tts=FailingTTS())

    task = service.next_chunk()
    assert task["audioUnavailable"] is True
    assert task["audioUrl"] == ""
    assert task["textEn"] == CHUNK_TEXT
