from datetime import timedelta
from urllib.parse import quote

import pytest
from sqlalchemy import select

from app.adapters.errors import ProviderError
from app.adapters.types import ASRResult, Phoneme, SentenceAssessment, WordAssessment
from app.db.models import ProviderLog, naive_utcnow
from app.db.repo import Repo
from app.db.seed import seed_scenarios
from app.domain.coach import FeedbackDraft
from app.domain.drill import SPEED_BY_LEVEL, retell_ok
from app.domain.level import ExpressionSession
from app.domain.weakness import normalize_text
from app.lib.cost import asr_cost
from app.services.drill_service import DrillService
from tests.helpers.wav import build_wav

ASR_TEXT = "I think it is good."
# The repeat turn goes through ffmpeg, so that test needs a real container, not arbitrary bytes.
REAL_WAV = build_wav(16000, 0.2, 300)
# Anything below the empty-recording threshold is rejected before a provider is called.
FAKE_AUDIO = b"x" * 2048
# A sine at 0 Hz is digital silence: the container is valid, but nothing was spoken into it.
SILENT_WAV = build_wav(16000, 0.3, 0)


class FakeASR:
    name, model = "fake-asr", "m"

    def transcribe(self, audio, *, ext, hotwords=None):
        return ASRResult(text=ASR_TEXT)


class FakeAssessment:
    name, model = "fake-soe", "m"

    def assess_sentence(self, pcm, ref_text):
        return SentenceAssessment(
            overall=72,
            words=[
                WordAssessment(
                    word="think",
                    score=71,
                    phonemes=[Phoneme(expected="th", actual="th", score=12)],
                )
            ],
        )


class FakeTTS:
    name, model = "fake-tts", "m"

    def speak(self, text, *, rate):
        return b"fake-mp3", "audio/mpeg"


class FakeLLM:
    name, model = "fake-llm", "m"

    def json(self, system, user, schema):
        from app.domain.coach import FeedbackList, Hint

        if schema is Hint:
            return Hint(question_zh="你好，我们好像没见过。", model_answer="I'm the new tenant.")
        return FeedbackList(
            items=[
                FeedbackDraft(
                    type="chunk",
                    severity="blocking",
                    span="good",
                    sayable_version="I think it is fine.",
                    reason_zh="更自然",
                    level_tag="i+1",
                ),
                FeedbackDraft(
                    type="grammar",
                    severity="noticeable",
                    span="it",
                    sayable_version="I think it is good.",
                    reason_zh="保持",
                    level_tag="i",
                ),
            ]
        )


def build_service(db_session) -> DrillService:
    seed_scenarios(db_session)
    return DrillService(
        Repo(db_session), FakeASR(), FakeAssessment(), FakeTTS(), FakeLLM(), hotwords=["nginx"]
    )


def submit_full(service, **kwargs):
    """Submit plus the background stage, refreshed into the shape the route eventually serves."""
    result = submit_turn_raw(service, **kwargs)
    if result["analyzePending"]:
        service.complete_analysis(result["turnId"])
        feedback = service.get_feedback(result["turnId"])
        result["feedback"] = [
            {
                "type": item["type"],
                "severity": item["severity"],
                "sayableVersion": item["sayableVersion"],
                "advancedVersion": item["advancedVersion"],
                "reasonZh": item["reasonZh"],
            }
            for item in feedback["items"]
        ]
        result["repeatTarget"] = feedback["repeatTarget"]
        result["assessment"] = feedback["assessment"]
        result["assessmentSkipped"] = feedback["assessmentSkipped"]
        result["analyzePending"] = feedback["analyzePending"]
    return result


def submit_turn_raw(service, **kwargs):
    return DrillService.submit_turn(service, **kwargs)


def test_fresh_install_drills_at_the_level_settings_reports(db_session):
    """Before onboarding there is no user row yet; once it exists, every endpoint has to agree on it."""
    service = build_service(db_session)
    reported = service.settings_view()
    session = service.start_session("dev.standup")
    assert session.difficulty == reported["level"]
    assert reported["onboarded"] is False


def test_a_fresh_install_opens_with_the_daily_scene(db_session):
    service = build_service(db_session)
    session = service.start_session()
    scenario = service.repo.find_scenario_by_id(session.scenario_id)
    assert scenario.slug == "daily.greeting"


def test_starting_again_continues_with_the_scene_resting_longest(db_session):
    repo = Repo(db_session)
    service = build_service(db_session)
    first = service.start_session()
    # Every scene gets its turn, stamped in the past so the order is not a clock race.
    for index in range(15):
        row = service.start_session()
        repo.update_session(row.id, started_at=naive_utcnow() - timedelta(minutes=index + 1))
    repo.update_session(first.id, started_at=naive_utcnow() - timedelta(days=30))
    # With all sixteen practiced, the one left alone longest comes back.
    assert service.start_session().scenario_id == first.scenario_id


class FragmentLLM(FakeLLM):
    """A blocking item whose sayable_version is a fragment, which is what the coach does when it
    only names the broken word instead of rewriting the sentence."""

    def json(self, system, user, schema):
        from app.domain.coach import FeedbackList

        return FeedbackList(
            items=[
                FeedbackDraft(
                    type="grammar",
                    severity="blocking",
                    span="do",
                    sayable_version="I did",
                    reason_zh="时态",
                    level_tag="i",
                )
            ]
        )


def test_fragment_feedback_is_never_the_repeat_target(db_session):
    seed_scenarios(db_session)
    service = DrillService(
        Repo(db_session), FakeASR(), FakeAssessment(), FakeTTS(), FragmentLLM(), hotwords=[]
    )
    session = service.start_session("dev.standup")
    result = submit_full(
        service,
        session_id=session.id,
        kind="speak_answer",
        audio=FAKE_AUDIO,
        ext="wav",
        duration_ms=6000,
    )
    assert result["feedback"][0]["sayableVersion"] == "I did"
    # The learner still sees the item, but a fragment can never become what the repeat turn asks
    # them to say.
    assert service.repo.repeat_target(session.id) is None
    rows = service.repo.feedback_of_turn(result["turnId"])
    assert [row.show_in_repeat for row in rows] == [False]


def test_repeat_after_uses_the_server_side_target(db_session):
    service = build_service(db_session)
    session = service.start_session("dev.standup")
    submit_full(
        service,
        session_id=session.id,
        kind="speak_answer",
        audio=FAKE_AUDIO,
        ext="wav",
        duration_ms=6000,
    )
    result = submit_full(
        service,
        session_id=session.id,
        kind="repeat_after",
        audio=REAL_WAV,
        ext="wav",
        duration_ms=6000,
    )
    assert result["assessment"]["words"][0]["phonemes"][0]["score"] == 12
    assert len(result["feedback"]) <= 2
    assert result["feedback"][0]["type"] == "pronunciation"
    # The key names the reference word and the phone position, never the recognized phone.
    # The same take also missed the target content, so both weaknesses are recorded.
    assert sorted((item["kind"], item["key"]) for item in service.library()["weak"]) == [
        ("missing_chunk", "i think it is fine"),
        ("phoneme", "think#0"),
    ]


def test_a_retake_never_asks_the_coach(db_session):
    class RecordingLLM(FakeLLM):
        def __init__(self) -> None:
            self.user = ""

        def json(self, system, user, schema):
            self.user = user
            return super().json(system, user, schema)

    seed_scenarios(db_session)
    llm = RecordingLLM()
    service = DrillService(
        Repo(db_session), FakeASR(), FakeAssessment(), FakeTTS(), llm, hotwords=[]
    )
    session = service.start_session("dev.standup")
    submit_full(
        service,
        session_id=session.id,
        kind="speak_answer",
        audio=FAKE_AUDIO,
        ext="wav",
        duration_ms=6000,
    )
    asked = llm.user
    result = submit_full(
        service,
        session_id=session.id,
        kind="repeat_after",
        audio=REAL_WAV,
        ext="wav",
        duration_ms=6000,
    )
    # The retake is judged on pronunciation alone: no second coach call, no wording items.
    assert llm.user == asked
    assert [item["type"] for item in result["feedback"]] == ["pronunciation"]


def test_the_fast_stage_returns_before_the_coach(db_session):
    service = build_service(db_session)
    session = service.start_session("dev.standup")
    result = submit_turn_raw(
        service,
        session_id=session.id,
        kind="speak_answer",
        audio=FAKE_AUDIO,
        ext="wav",
        duration_ms=6000,
    )
    assert result["analyzePending"] is True
    assert result["feedback"] == []
    assert result["repeatTarget"] is None

    assert service.complete_analysis(result["turnId"]) is True
    feedback = service.get_feedback(result["turnId"])
    assert feedback["analyzePending"] is False
    assert feedback["repeatTarget"] == "I think it is fine."
    # The background stage runs once; a second call is a no-op.
    assert service.complete_analysis(result["turnId"]) is False


def test_speak_answer_skips_assessment(db_session):
    service = build_service(db_session)
    session = service.start_session("daily.greeting")
    result = submit_full(
        service,
        session_id=session.id,
        kind="speak_answer",
        audio=FAKE_AUDIO,
        ext="wav",
        duration_ms=6000,
    )
    assert result["assessment"] is None


class EchoASR(FakeASR):
    """Repeats a fixed line, which is how a learner who understood the audio would retell it."""

    def __init__(self, text: str) -> None:
        self.text = text

    def transcribe(self, audio, *, ext, hotwords=None):
        return ASRResult(text=self.text)


class CaptureLLM(FakeLLM):
    """Keeps the user message so a test can prove what the coach was told."""

    def __init__(self) -> None:
        self.user = ""

    def json(self, system, user, schema):
        from app.domain.coach import FeedbackList

        self.user = user
        return FeedbackList(items=[])


def test_listening_turn_keeps_its_own_instruction(db_session):
    service = build_service(db_session)
    session = service.start_session("daily.greeting")
    task = service.next_task(session.id)
    assert task["kind"] == "listen_retell"
    # The scene hint tells the learner what to answer, which is the next turn's job; showing it
    # here would describe a reply before the audio has been understood.
    assert task["hintZh"] == "先听，然后说说你听到什么"


class CountingTTS(FakeTTS):
    """Records what was rendered, so a task can be checked to warm exactly one clip."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, float]] = []

    def speak(self, text, *, rate):
        self.calls.append((text, rate))
        return super().speak(text, rate=rate)


def test_the_task_audio_is_a_link_to_the_warmed_clip(db_session, tmp_path):
    seed_scenarios(db_session)
    tts = CountingTTS()
    service = DrillService(
        Repo(db_session), FakeASR(), FakeAssessment(), tts, FakeLLM(), hotwords=[]
    )
    session = service.start_session("daily.greeting")
    task = service.next_task(session.id)
    rate = SPEED_BY_LEVEL[task["difficulty"]]
    # The clip is rendered before the turn starts, so the first tap plays instantly.
    assert tts.calls == [(task["promptText"], rate)]
    assert task["aiAudioUrl"] == f"/api/tts?text={quote(task['promptText'])}&rate={rate}"
    # The link names that cache entry: nothing is copied into the audio folder.
    assert not (tmp_path / "data" / "audio").exists()


def test_the_coach_is_told_which_question_the_answer_belongs_to(db_session):
    seed_scenarios(db_session)
    llm = CaptureLLM()
    service = DrillService(
        Repo(db_session), FakeASR(), FakeAssessment(), FakeTTS(), llm, hotwords=[]
    )
    session = service.start_session("daily.greeting")
    question = service.next_task(session.id)["promptText"]

    result = submit_full(
        service,
        session_id=session.id,
        kind="speak_answer",
        audio=FAKE_AUDIO,
        ext="wav",
        duration_ms=6000,
    )
    assert result["echo"] is False
    # Without the question the coach rewrites whatever it is handed, including the question.
    assert "answering" in llm.user
    assert question in llm.user


def test_reading_the_question_back_is_rejected_without_asking_the_coach(db_session):
    seed_scenarios(db_session)
    llm = CaptureLLM()
    service = DrillService(
        Repo(db_session), FakeASR(), FakeAssessment(), FakeTTS(), llm, hotwords=[]
    )
    session = service.start_session("daily.greeting")
    question = service.next_task(session.id)["promptText"]

    echoer = DrillService(
        Repo(db_session), EchoASR(question), FakeAssessment(), FakeTTS(), llm, hotwords=[]
    )
    result = submit_full(
        echoer,
        session_id=session.id,
        kind="speak_answer",
        audio=FAKE_AUDIO,
        ext="wav",
        duration_ms=6000,
    )
    assert result["echo"] is True
    assert result["feedback"] == []
    # Reading the question is not a sentence to rewrite, so no item and no repeat target exist.
    assert llm.user == ""
    assert echoer.repo.repeat_target(session.id) is None


def test_listening_turn_reports_the_sentence_and_the_retell_verdict(db_session):
    service = build_service(db_session)
    session = service.start_session("daily.greeting")
    task = service.next_task(session.id)

    # Same sentence back: the retell is judged correct and the client can reveal the original.
    caught = DrillService(
        Repo(db_session),
        EchoASR(task["promptText"]),
        FakeAssessment(),
        FakeTTS(),
        FakeLLM(),
        hotwords=[],
    )
    result = submit_full(
        caught,
        session_id=session.id,
        kind="listen_retell",
        audio=FAKE_AUDIO,
        ext="wav",
        duration_ms=6000,
    )
    assert result["targetText"] == task["promptText"]
    assert result["retellOk"] is True

    # A different sentence misses, but the original still comes back so the learner can compare.
    missed = submit_full(
        service,
        session_id=session.id,
        kind="listen_retell",
        audio=FAKE_AUDIO,
        ext="wav",
        duration_ms=6000,
    )
    assert missed["targetText"] == task["promptText"]
    assert missed["retellOk"] is False


def test_empty_audio_is_rejected_before_any_provider_call(db_session):
    service = build_service(db_session)
    session = service.start_session("daily.greeting")
    with pytest.raises(ValueError, match="没有录到声音"):
        submit_full(
            service,
            session_id=session.id,
            kind="speak_answer",
            audio=b"",
            ext="wav",
            duration_ms=300,
        )
    # Nothing was stored and no turn was counted, so the learner can simply record again.
    assert service.repo.count_turns(session.id) == 0


class FailingASR:
    """Rejects the clip the way the provider does when there is nothing to transcribe."""

    name, model = "fake-asr", "m"

    def transcribe(self, audio, *, ext, hotwords=None):
        raise ProviderError("asr", "400", False, "{}")


def test_silence_asks_for_another_take_instead_of_a_server_error(db_session):
    seed_scenarios(db_session)
    service = DrillService(
        Repo(db_session), FailingASR(), FakeAssessment(), FakeTTS(), FakeLLM(), hotwords=[]
    )
    session = service.start_session("daily.greeting")
    with pytest.raises(ValueError, match="没有录到声音"):
        submit_full(
            service,
            session_id=session.id,
            kind="listen_retell",
            audio=SILENT_WAV,
            ext="wav",
            duration_ms=2000,
        )


def test_a_provider_failure_on_real_speech_stays_a_provider_failure(db_session):
    seed_scenarios(db_session)
    service = DrillService(
        Repo(db_session), FailingASR(), FakeAssessment(), FakeTTS(), FakeLLM(), hotwords=[]
    )
    session = service.start_session("daily.greeting")
    # Something was said, so the failure belongs to the provider and must not be blamed on the
    # learner's microphone.
    with pytest.raises(ProviderError):
        submit_full(
            service,
            session_id=session.id,
            kind="listen_retell",
            audio=REAL_WAV,
            ext="wav",
            duration_ms=2000,
        )


def test_the_repeat_take_ends_the_session(db_session):
    seed_scenarios(db_session)
    service = DrillService(
        Repo(db_session), FakeASR(), FakeAssessment(), FakeTTS(), FakeLLM(), hotwords=[]
    )
    session = service.start_session("dev.standup")
    question = service.next_task(session.id)["promptText"]
    catcher = DrillService(
        Repo(db_session), EchoASR(question), FakeAssessment(), FakeTTS(), FakeLLM(), hotwords=[]
    )
    submit_full(
        catcher,
        session_id=session.id,
        kind="listen_retell",
        audio=FAKE_AUDIO,
        ext="wav",
        duration_ms=6000,
    )
    submit_full(
        service,
        session_id=session.id,
        kind="speak_answer",
        audio=FAKE_AUDIO,
        ext="wav",
        duration_ms=6000,
    )
    assert service.next_task(session.id)["kind"] == "repeat_after"
    submit_full(
        service,
        session_id=session.id,
        kind="repeat_after",
        audio=REAL_WAV,
        ext="wav",
        duration_ms=6000,
    )
    # The retake is the uptake of the answer; once it is done the session has nothing left.
    assert service.next_task(session.id)["kind"] == "settle"


def test_repeat_turn_refuses_a_silent_take(db_session):
    service = build_service(db_session)
    session = service.start_session("dev.standup")
    submit_full(
        service,
        session_id=session.id,
        kind="speak_answer",
        audio=FAKE_AUDIO,
        ext="wav",
        duration_ms=6000,
    )
    with pytest.raises(ValueError, match="没有录到声音"):
        submit_full(
            service,
            session_id=session.id,
            kind="repeat_after",
            audio=SILENT_WAV,
            ext="wav",
            duration_ms=2000,
        )


def test_answer_with_nothing_to_fix_ends_the_session(db_session):
    seed_scenarios(db_session)
    service = DrillService(
        Repo(db_session), FakeASR(), FakeAssessment(), FakeTTS(), CaptureLLM(), hotwords=[]
    )
    session = service.start_session("daily.greeting")
    question = service.next_task(session.id)["promptText"]
    # A passing retell keeps the listening turn from creating a blocking item of its own.
    catcher = DrillService(
        Repo(db_session),
        EchoASR(question),
        FakeAssessment(),
        FakeTTS(),
        CaptureLLM(),
        hotwords=[],
    )
    submit_full(
        catcher,
        session_id=session.id,
        kind="listen_retell",
        audio=FAKE_AUDIO,
        ext="wav",
        duration_ms=6000,
    )
    result = submit_full(
        service,
        session_id=session.id,
        kind="speak_answer",
        audio=FAKE_AUDIO,
        ext="wav",
        duration_ms=6000,
    )
    assert result["repeatTarget"] is None
    # A correct answer leaves nothing to say back, and the session has to be finishable.
    task = service.next_task(session.id)
    assert task["kind"] == "settle"
    assert task["aiAudioUrl"] == ""


def test_answer_with_a_blocking_item_leads_to_the_repeat_turn(db_session):
    seed_scenarios(db_session)
    service = DrillService(
        Repo(db_session), FakeASR(), FakeAssessment(), FakeTTS(), FakeLLM(), hotwords=[]
    )
    session = service.start_session("dev.standup")
    question = service.next_task(session.id)["promptText"]
    catcher = DrillService(
        Repo(db_session),
        EchoASR(question),
        FakeAssessment(),
        FakeTTS(),
        FakeLLM(),
        hotwords=[],
    )
    submit_full(
        catcher,
        session_id=session.id,
        kind="listen_retell",
        audio=FAKE_AUDIO,
        ext="wav",
        duration_ms=6000,
    )
    result = submit_full(
        service,
        session_id=session.id,
        kind="speak_answer",
        audio=FAKE_AUDIO,
        ext="wav",
        duration_ms=6000,
    )
    assert result["repeatTarget"] == result["feedback"][0]["sayableVersion"]
    assert service.next_task(session.id)["kind"] == "repeat_after"


class HintLLM(FakeLLM):
    """Answers both schemas and counts calls, so a reused hint can be told from a regenerated one."""

    def __init__(self) -> None:
        self.calls = 0
        self.user = ""

    def json(self, system, user, schema):
        from app.domain.coach import FeedbackList, Hint

        self.calls += 1
        self.user = user
        if schema is Hint:
            return Hint(question_zh="你好，我们好像没见过。", model_answer="I'm the new tenant.")
        return FeedbackList(items=[])


def test_the_hint_translates_the_question_and_offers_an_answer(db_session):
    seed_scenarios(db_session)
    llm = HintLLM()
    service = DrillService(
        Repo(db_session), FakeASR(), FakeAssessment(), FakeTTS(), llm, hotwords=[]
    )
    session = service.start_session("daily.greeting")
    question = service.next_task(session.id)["promptText"]

    hint = service.hint(session.id)
    assert hint["questionZh"] == "你好，我们好像没见过。"
    assert hint["modelAnswer"] == "I'm the new tenant."
    # The hint describes the question that was actually served, not a fresh one.
    assert llm.user == question

    # Asking again reuses the stored hint instead of paying for another generation.
    assert service.hint(session.id)["modelAnswer"] == "I'm the new tenant."
    assert llm.calls == 1


def test_the_hint_needs_a_question_to_describe(db_session):
    service = build_service(db_session)
    session = service.start_session("daily.greeting")
    # Nothing has been served yet, so there is no sentence the learner could be stuck on.
    with pytest.raises(ValueError, match="问题"):
        service.hint(session.id)


def test_a_reading_take_is_scored_for_pronunciation_only(db_session):
    seed_scenarios(db_session)
    service = DrillService(
        Repo(db_session), FakeASR(), FakeAssessment(), FakeTTS(), FakeLLM(), hotwords=[]
    )
    session = service.start_session("daily.greeting")
    service.next_task(session.id)
    service.hint(session.id)

    result = submit_full(
        service,
        session_id=session.id,
        kind="speak_answer",
        audio=REAL_WAV,
        ext="wav",
        duration_ms=6000,
        assisted=True,
    )
    # The learner read the reference answer, so there is no wording to improve and no echo.
    assert result["echo"] is False
    assert [item["type"] for item in result["feedback"]] == ["pronunciation"]
    assert result["repeatTarget"] is None
    # Nothing is left to say back, so the session ends instead of asking for a retake.
    assert service.next_task(session.id)["kind"] == "settle"


def test_a_reading_take_needs_the_reference_first(db_session):
    service = build_service(db_session)
    session = service.start_session("daily.greeting")
    service.next_task(session.id)
    with pytest.raises(ValueError, match="先看提示"):
        submit_full(
            service,
            session_id=session.id,
            kind="speak_answer",
            audio=FAKE_AUDIO,
            ext="wav",
            duration_ms=6000,
            assisted=True,
        )


def test_retell_ok_judges_content_words_only():
    assert retell_ok(
        "yesterday I worked on the login page and nothing is blocking me",
        "What did you work on yesterday, and is anything blocking you?",
    )
    assert not retell_ok("I do not know", "What did you work on yesterday?")


def test_two_misunderstandings_slow_only_this_session(db_session):
    service = build_service(db_session)
    service.repo.mark_onboarded(3)
    session = service.start_session("dev.standup")
    assert session.difficulty == 3
    # One tap is noise; two inside one session slow the audio without waiting for the session to end.
    service.report_misunderstood(session.id)
    assert session.difficulty == 3
    service.report_misunderstood(session.id)
    assert session.difficulty == 2
    # The persistent level is settled at finish; the next session opens at the user's level.
    assert service.repo.ensure_user().listening_level == 3
    assert service.start_session("dev.standup").difficulty == 3


def test_a_session_slows_down_at_most_once(db_session):
    service = build_service(db_session)
    service.repo.mark_onboarded(3)
    session = service.start_session("dev.standup")
    for _ in range(4):
        service.report_misunderstood(session.id)
    assert session.difficulty == 2


def test_transcript_correction_keeps_the_analysis(db_session):
    service = build_service(db_session)
    session = service.start_session("dev.standup")
    result = submit_full(
        service,
        session_id=session.id,
        kind="speak_answer",
        audio=FAKE_AUDIO,
        ext="wav",
        duration_ms=6000,
    )
    before = service.get_feedback(result["turnId"])["items"]

    got = service.edit_transcript(result["turnId"], "  I think it is fine.  ")
    assert got == {
        "transcript": "I think it is fine.",
        "transcriptEdited": True,
        "retellOk": None,
    }

    feedback = service.get_feedback(result["turnId"])
    assert feedback["transcript"] == "I think it is fine."
    assert feedback["transcriptEdited"] is True
    # The correction changes what was heard, not what the coach already said about it.
    assert feedback["items"] == before


def test_transcript_correction_rejects_empty_text(db_session):
    service = build_service(db_session)
    session = service.start_session("dev.standup")
    result = submit_full(
        service,
        session_id=session.id,
        kind="speak_answer",
        audio=FAKE_AUDIO,
        ext="wav",
        duration_ms=6000,
    )
    with pytest.raises(ValueError, match="不能为空"):
        service.edit_transcript(result["turnId"], "   ")
    assert service.repo.find_turn(result["turnId"]).transcript_edited is False


def test_provider_log_carries_token_usage_and_cost(db_session):
    class UsageLLM(FakeLLM):
        last_usage = (1000, 500)

    seed_scenarios(db_session)
    service = DrillService(
        Repo(db_session), FakeASR(), FakeAssessment(), FakeTTS(), UsageLLM(), hotwords=[]
    )
    session = service.start_session("dev.standup")
    submit_full(
        service,
        session_id=session.id,
        kind="speak_answer",
        audio=FAKE_AUDIO,
        ext="wav",
        duration_ms=6000,
    )
    rows = list(db_session.scalars(select(ProviderLog)).all())
    llm_row = next(row for row in rows if row.provider == "fake-llm")
    assert llm_row.input_units == 1500
    assert llm_row.cost_estimate == 6000
    asr_row = next(row for row in rows if row.provider == "fake-asr")
    assert asr_row.cost_estimate == asr_cost(len(FAKE_AUDIO))


def test_llm_failure_still_saves_the_turn(db_session):
    class BrokenLLM(FakeLLM):
        def json(self, system, user, schema):
            raise RuntimeError("boom")

    seed_scenarios(db_session)
    service = DrillService(
        Repo(db_session), FakeASR(), FakeAssessment(), FakeTTS(), BrokenLLM(), hotwords=[]
    )
    session = service.start_session("dev.standup")
    result = submit_full(
        service,
        session_id=session.id,
        kind="speak_answer",
        audio=FAKE_AUDIO,
        ext="wav",
        duration_ms=6000,
    )
    assert result["analyzePending"] is True
    assert result["transcript"] == ASR_TEXT


def test_a_pending_turn_is_analyzed_offline(db_session):
    class BrokenLLM(FakeLLM):
        def json(self, system, user, schema):
            raise RuntimeError("boom")

    seed_scenarios(db_session)
    service = DrillService(
        Repo(db_session), FakeASR(), FakeAssessment(), FakeTTS(), BrokenLLM(), hotwords=[]
    )
    session = service.start_session("dev.standup")
    result = submit_full(
        service,
        session_id=session.id,
        kind="speak_answer",
        audio=FAKE_AUDIO,
        ext="wav",
        duration_ms=6000,
    )
    assert result["analyzePending"] is True

    service.llm = FakeLLM()
    assert service.reanalyze_turn(result["turnId"]) is True
    feedback = service.get_feedback(result["turnId"])
    assert feedback["analyzePending"] is False
    assert feedback["items"][0]["sayableVersion"] == "I think it is fine."
    assert feedback["items"][0]["showInRepeat"] is True
    # A completed turn is not analyzed a second time.
    assert service.reanalyze_turn(result["turnId"]) is False


def test_a_failed_rerun_keeps_the_pending_flag(db_session):
    class BrokenLLM(FakeLLM):
        def json(self, system, user, schema):
            raise RuntimeError("boom")

    seed_scenarios(db_session)
    service = DrillService(
        Repo(db_session), FakeASR(), FakeAssessment(), FakeTTS(), BrokenLLM(), hotwords=[]
    )
    session = service.start_session("dev.standup")
    result = submit_full(
        service,
        session_id=session.id,
        kind="speak_answer",
        audio=FAKE_AUDIO,
        ext="wav",
        duration_ms=6000,
    )
    assert service.reanalyze_turn(result["turnId"]) is False
    assert service.get_feedback(result["turnId"])["analyzePending"] is True


class QuietAssessment(FakeAssessment):
    """Every phone scores well, so no pronunciation item competes with the content check."""

    def assess_sentence(self, pcm, ref_text):
        return SentenceAssessment(
            overall=90,
            words=[
                WordAssessment(
                    word="think",
                    score=90,
                    phonemes=[Phoneme(expected="th", actual="th", score=90)],
                )
            ],
        )


class QuietLLM(FakeLLM):
    """One noticeable item, so the repeat target exists without a blocking trigger."""

    def json(self, system, user, schema):
        from app.domain.coach import FeedbackList

        return FeedbackList(
            items=[
                FeedbackDraft(
                    type="chunk",
                    severity="noticeable",
                    span="good",
                    sayable_version="I think it is fine.",
                    reason_zh="更自然",
                    level_tag="i+1",
                )
            ]
        )


def test_due_chunks_come_oldest_first(db_session):
    service = build_service(db_session)
    now = naive_utcnow()
    service.repo.upsert_chunk(text_en="Later.", intent_zh="重说通过", due_at=now)
    service.repo.upsert_chunk(
        text_en="Earlier.", intent_zh="重说通过", due_at=now - timedelta(minutes=5)
    )
    # The queue is a schedule, so insertion order must not decide what is reviewed first.
    assert [row.text_en for row in service.repo.due_chunks()] == ["Earlier.", "Later."]


def test_the_same_sentence_is_stored_once(db_session):
    service = build_service(db_session)
    service.repo.upsert_chunk(text_en="I think it is fine.", intent_zh="重说通过")
    service.repo.upsert_chunk(text_en="I think it is fine.", intent_zh="重说通过")
    assert [item["textEn"] for item in service.library()["due"]] == ["I think it is fine."]


def test_the_library_pages_the_full_corpus_newest_first(db_session):
    service = build_service(db_session)
    now = naive_utcnow()
    for index in range(3):
        service.repo.upsert_chunk(
            text_en=f"Sentence {index}.",
            intent_zh="重说通过",
            created_at=now - timedelta(minutes=index),
        )
    page = service.library_chunks(limit=2, offset=0)
    assert page["total"] == 3
    assert [item["textEn"] for item in page["items"]] == ["Sentence 0.", "Sentence 1."]
    rest = service.library_chunks(limit=2, offset=2)
    assert [item["textEn"] for item in rest["items"]] == ["Sentence 2."]


def test_a_drill_listening_turn_always_plays_the_scene_question(db_session):
    seed_scenarios(db_session)
    service = build_service(db_session)
    service.repo.upsert_chunk(text_en="I went to the office yesterday.", intent_zh="重说通过")

    session = service.start_session("daily.greeting")
    task = service.next_task(session.id)
    # Reviewing saved sentences is its own mode: a session never opens with one.
    assert task["kind"] == "listen_retell"
    assert task["promptText"] != "I went to the office yesterday."
    assert service.repo.due_chunks() != []


def test_mismatched_repeat_does_not_store_a_chunk(db_session):
    seed_scenarios(db_session)
    service = DrillService(
        Repo(db_session), FakeASR(), QuietAssessment(), FakeTTS(), QuietLLM(), hotwords=[]
    )
    session = service.start_session("dev.standup")
    submit_full(
        service,
        session_id=session.id,
        kind="speak_answer",
        audio=FAKE_AUDIO,
        ext="wav",
        duration_ms=6000,
    )
    submit_full(
        service,
        session_id=session.id,
        kind="repeat_after",
        audio=REAL_WAV,
        ext="wav",
        duration_ms=6000,
    )
    assert service.library()["due"] == []


def test_repeat_that_says_the_target_stores_a_chunk(db_session):
    class MatchingASR(FakeASR):
        def transcribe(self, audio, *, ext, hotwords=None):
            return ASRResult(text="I think it is fine.")

    seed_scenarios(db_session)
    service = DrillService(
        Repo(db_session), MatchingASR(), QuietAssessment(), FakeTTS(), QuietLLM(), hotwords=[]
    )
    session = service.start_session("dev.standup")
    submit_full(
        service,
        session_id=session.id,
        kind="speak_answer",
        audio=FAKE_AUDIO,
        ext="wav",
        duration_ms=6000,
    )
    submit_full(
        service,
        session_id=session.id,
        kind="repeat_after",
        audio=REAL_WAV,
        ext="wav",
        duration_ms=6000,
    )
    assert service.library()["due"][0]["textEn"] == "I think it is fine."


def test_the_session_summary_reviews_turns_feedback_and_chunks(db_session):
    class MatchingASR(FakeASR):
        def transcribe(self, audio, *, ext, hotwords=None):
            return ASRResult(text="I think it is fine.")

    seed_scenarios(db_session)
    service = DrillService(
        Repo(db_session), MatchingASR(), QuietAssessment(), FakeTTS(), QuietLLM(), hotwords=[]
    )
    session = service.start_session("dev.standup")
    submit_full(
        service,
        session_id=session.id,
        kind="speak_answer",
        audio=FAKE_AUDIO,
        ext="wav",
        duration_ms=6000,
    )
    submit_full(
        service,
        session_id=session.id,
        kind="repeat_after",
        audio=REAL_WAV,
        ext="wav",
        duration_ms=6000,
    )

    summary = service.session_summary(session.id)
    assert summary["scenario"]["slug"] == "dev.standup"
    assert summary["scenario"]["titleEn"] == "Daily Standup"
    assert [turn["kind"] for turn in summary["turns"]] == ["speak_answer", "repeat_after"]
    answer = summary["turns"][0]
    assert answer["feedback"][0]["sayableVersion"] == "I think it is fine."
    assert answer["audioUrl"].startswith("/api/audio/")
    assert summary["chunks"] == [{"textEn": "I think it is fine.", "intentZh": "重说通过"}]


def feedback_row(turn_id: str, type_: str, severity: str) -> dict:
    return {
        "turn_id": turn_id,
        "type": type_,
        "severity": severity,
        "sayable_version": "I think it is fine.",
        "reason_zh": "x",
        "level_tag": "i",
        "show_in_repeat": False,
    }


def add_expression_session(service, *, repeat_ok: bool | None, blocking: int = 0):
    scenario = service.repo.find_scenario_by_slug("dev.standup")
    session = service.repo.insert_session(scenario_id=scenario.id, difficulty=2)
    answer = service.repo.insert_turn(
        session_id=session.id, index=0, kind="speak_answer", transcript="x", retell_ok=None
    )
    for _ in range(blocking):
        service.repo.insert_feedback([feedback_row(answer.id, "grammar", "blocking")])
    if repeat_ok is not None:
        service.repo.insert_turn(
            session_id=session.id,
            index=1,
            kind="repeat_after",
            transcript="I think it is fine.",
            retell_ok=repeat_ok,
            target_text="I think it is fine.",
        )
    return session


def test_two_quiet_expression_sessions_raise_the_speaking_level(db_session):
    service = build_service(db_session)
    service.repo.mark_onboarded(2)
    for _ in range(2):
        session = add_expression_session(service, repeat_ok=True)
        service.finish_session(session.id)

    user = service.repo.ensure_user()
    assert user.speaking_level == 2
    events = [row for row in service.repo.level_history() if row.dimension == "speaking"]
    assert [(row.from_level, row.to_level, row.reason, row.source) for row in events] == [
        (1, 2, "auto_up", "auto")
    ]


def test_two_perfect_sessions_without_a_repeat_raise_the_speaking_level(db_session):
    service = build_service(db_session)
    service.repo.mark_onboarded(2)
    for _ in range(2):
        session = add_expression_session(service, repeat_ok=None)
        service.finish_session(session.id)

    # Nothing needed changing, so there was no retake to adopt; that still counts as clean.
    assert service.repo.ensure_user().speaking_level == 2


def test_a_missed_repeat_lowers_the_speaking_level(db_session):
    service = build_service(db_session)
    service.repo.mark_onboarded(3)
    session = add_expression_session(service, repeat_ok=False)
    service.finish_session(session.id)

    user = service.repo.ensure_user()
    assert user.speaking_level == 1
    events = [row for row in service.repo.level_history() if row.dimension == "speaking"]
    assert [(row.from_level, row.to_level, row.reason, row.source) for row in events] == [
        (2, 1, "auto_down", "auto")
    ]


def test_a_listening_change_keeps_the_speaking_level(db_session):
    service = build_service(db_session)
    service.repo.mark_onboarded(2)
    service.repo.update_speaking_level(3)
    service.repo.update_listening_level(1)

    user = service.repo.ensure_user()
    assert (user.listening_level, user.speaking_level) == (1, 3)


def test_expression_stats_ignore_listening_and_pronunciation(db_session):
    service = build_service(db_session)
    scenario = service.repo.find_scenario_by_slug("dev.standup")
    session = service.repo.insert_session(scenario_id=scenario.id, difficulty=2)
    listen = service.repo.insert_turn(
        session_id=session.id, index=0, kind="listen_retell", transcript="x", retell_ok=False
    )
    service.repo.insert_feedback([feedback_row(listen.id, "fluency", "blocking")])
    answer = service.repo.insert_turn(
        session_id=session.id, index=1, kind="speak_answer", transcript="x", retell_ok=None
    )
    service.repo.insert_feedback([feedback_row(answer.id, "grammar", "blocking")])
    service.repo.insert_feedback([feedback_row(answer.id, "pronunciation", "blocking")])
    repeat = service.repo.insert_turn(
        session_id=session.id,
        index=2,
        kind="repeat_after",
        transcript="x",
        retell_ok=True,
        target_text="x",
    )
    service.repo.insert_feedback([feedback_row(repeat.id, "pronunciation", "blocking")])
    service.repo.update_session(session.id, status="completed", ended_at=naive_utcnow())

    assert service.repo.recent_expression_stats(2) == [
        ExpressionSession(blocking=1, repeats=1, adopted=1)
    ]


def test_settings_history_carries_the_dimension(db_session):
    service = build_service(db_session)
    service.repo.insert_level_event(
        dimension="speaking", from_level=1, to_level=2, source="auto", reason="auto_up"
    )

    view = service.settings_view()
    assert view["history"][0]["dimension"] == "speaking"
    assert view["speakingLevel"] == service.repo.ensure_user().speaking_level


def test_home_progress_reports_the_daily_goal_and_streak(db_session):
    service = build_service(db_session)
    session = service.start_session("daily.greeting")
    service.repo.insert_turn(session_id=session.id, index=0, kind="listen_retell", audio_ms=59_000)
    view = service.settings_view()
    assert view["todayDone"] is False
    assert view["streakDays"] == 1

    service.repo.insert_turn(session_id=session.id, index=1, kind="speak_answer", audio_ms=1_000)
    assert service.settings_view()["todayDone"] is True


def test_expression_stats_skip_sessions_without_an_answer(db_session):
    service = build_service(db_session)
    scenario = service.repo.find_scenario_by_slug("dev.standup")
    session = service.repo.insert_session(scenario_id=scenario.id, difficulty=2)
    service.repo.insert_turn(
        session_id=session.id, index=0, kind="listen_retell", transcript="x", retell_ok=False
    )
    service.repo.update_session(session.id, status="completed", ended_at=naive_utcnow())

    # A session that never reached the answer is not evidence about expression.
    assert service.repo.recent_expression_stats(2) == []


def test_finishing_the_same_session_twice_does_not_stack_an_upgrade(db_session):
    service = build_service(db_session)
    service.repo.mark_onboarded(2)
    first = add_expression_session(service, repeat_ok=True)
    service.finish_session(first.id)
    second = add_expression_session(service, repeat_ok=True)
    service.finish_session(second.id)
    assert service.repo.ensure_user().speaking_level == 2

    service.finish_session(second.id)
    # The same two sessions must not be counted a third time.
    assert service.repo.ensure_user().speaking_level == 2


class FailingAssessment(FakeAssessment):
    def assess_sentence(self, pcm, ref_text):
        raise ProviderError("assessment", "500", True, "down")


class FailingTTS(FakeTTS):
    def speak(self, text, *, rate):
        raise ProviderError("tts", "500", True, "down")


def test_an_assessment_outage_saves_the_turn_without_pronunciation(db_session):
    seed_scenarios(db_session)
    service = DrillService(
        Repo(db_session), FakeASR(), FailingAssessment(), FakeTTS(), FakeLLM(), hotwords=[]
    )
    session = service.start_session("daily.greeting")
    service.next_task(session.id)
    service.hint(session.id)

    result = submit_full(
        service,
        session_id=session.id,
        kind="speak_answer",
        audio=REAL_WAV,
        ext="wav",
        duration_ms=6000,
        assisted=True,
    )
    assert result["assessmentSkipped"] is True
    assert result["assessment"] is None
    assert result["feedback"] == []


def test_a_tts_outage_returns_a_text_task(db_session):
    seed_scenarios(db_session)
    service = DrillService(
        Repo(db_session), FakeASR(), FakeAssessment(), FailingTTS(), FakeLLM(), hotwords=[]
    )
    session = service.start_session("dev.standup")

    task = service.next_task(session.id)
    assert task["audioUnavailable"] is True
    assert task["aiAudioUrl"] == ""
    assert task["promptText"]


class WrongASR(FakeASR):
    def transcribe(self, audio, *, ext, hotwords=None):
        return ASRResult(text="I really do not know this")


def test_a_failed_retell_records_a_fluency_weakness(db_session):
    seed_scenarios(db_session)
    service = DrillService(
        Repo(db_session), WrongASR(), FakeAssessment(), FakeTTS(), FakeLLM(), hotwords=[]
    )
    session = service.start_session("daily.greeting")
    question = service.next_task(session.id)["promptText"]

    submit_full(
        service,
        session_id=session.id,
        kind="listen_retell",
        audio=FAKE_AUDIO,
        ext="wav",
        duration_ms=4000,
    )
    assert [(row.kind, row.key, row.evidence_count) for row in service.repo.list_weakness()] == [
        ("fluency", normalize_text(question), 1)
    ]


def test_library_weakness_shows_the_readable_sentence(db_session):
    seed_scenarios(db_session)
    service = DrillService(
        Repo(db_session), WrongASR(), FakeAssessment(), FakeTTS(), FakeLLM(), hotwords=[]
    )
    session = service.start_session("daily.greeting")
    question = service.next_task(session.id)["promptText"]
    miss_retell(service, session.id)

    fluency = next(w for w in service.library()["weak"] if w["kind"] == "fluency")
    # The key stays normalized for accumulation; the display recovers the original casing/punctuation.
    assert fluency["key"] == normalize_text(question)
    assert fluency["text"] == question


def test_a_missed_repeat_records_the_missing_chunk(db_session):
    seed_scenarios(db_session)
    service = DrillService(
        Repo(db_session), WrongASR(), QuietAssessment(), FakeTTS(), QuietLLM(), hotwords=[]
    )
    session = service.start_session("dev.standup")
    submit_full(
        service,
        session_id=session.id,
        kind="speak_answer",
        audio=FAKE_AUDIO,
        ext="wav",
        duration_ms=4000,
    )
    submit_full(
        service,
        session_id=session.id,
        kind="repeat_after",
        audio=REAL_WAV,
        ext="wav",
        duration_ms=4000,
    )

    assert [(row.kind, row.key, row.evidence_count) for row in service.repo.list_weakness()] == [
        ("missing_chunk", "i think it is fine", 1)
    ]


def test_library_reports_the_weakness_kind(db_session):
    service = build_service(db_session)
    service.repo.bump_weakness("missing_chunk", "i think it is fine")

    assert service.library()["weak"] == [
        {"kind": "missing_chunk", "key": "i think it is fine", "evidenceCount": 1, "text": None}
    ]


def test_recurring_weaknesses_need_three_evidence(db_session):
    service = build_service(db_session)
    for _ in range(2):
        service.repo.bump_weakness("missing_chunk", "i think it is fine")
    assert service.repo.recurring_weaknesses() == []

    service.repo.bump_weakness("missing_chunk", "i think it is fine")
    assert [(hint.kind, hint.key, hint.count) for hint in service.repo.recurring_weaknesses()] == [
        ("missing_chunk", "i think it is fine", 3)
    ]


class GrammarOnlyLLM(FakeLLM):
    def json(self, system, user, schema):
        from app.domain.coach import FeedbackList

        return FeedbackList(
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


def test_a_recurring_missing_chunk_is_forced_into_the_feedback(db_session):
    seed_scenarios(db_session)
    service = DrillService(
        Repo(db_session), FakeASR(), FakeAssessment(), FakeTTS(), GrammarOnlyLLM(), hotwords=[]
    )
    for _ in range(3):
        service.repo.bump_weakness("missing_chunk", "i think it is fine")
    session = service.start_session("dev.standup")

    result = submit_full(
        service,
        session_id=session.id,
        kind="speak_answer",
        audio=FAKE_AUDIO,
        ext="wav",
        duration_ms=4000,
    )
    assert [
        (item["type"], item["severity"], item["sayableVersion"]) for item in result["feedback"]
    ] == [("chunk", "noticeable", "I think it is fine")]


def test_finishing_after_an_in_session_drop_does_not_drop_again(db_session):
    service = build_service(db_session)
    service.repo.mark_onboarded(3)
    earlier = add_retell_session(service, ok=False)
    service.finish_session(earlier.id)

    session = service.start_session("dev.standup")
    service.repo.insert_turn(
        session_id=session.id, index=0, kind="listen_retell", transcript="x", retell_ok=False
    )
    service.report_misunderstood(session.id)
    service.report_misunderstood(session.id)
    assert session.difficulty == 2

    service.finish_session(session.id)
    # Two failed sessions would settle a drop, but this one already slowed its own audio.
    assert service.repo.ensure_user().listening_level == 3


def test_a_failed_retell_does_not_move_the_level(db_session):
    seed_scenarios(db_session)
    service = DrillService(
        Repo(db_session), WrongASR(), FakeAssessment(), FakeTTS(), FakeLLM(), hotwords=[]
    )
    service.repo.mark_onboarded(3)
    session = service.start_session("daily.greeting")
    service.next_task(session.id)

    submit_full(
        service,
        session_id=session.id,
        kind="listen_retell",
        audio=FAKE_AUDIO,
        ext="wav",
        duration_ms=4000,
    )
    # A single miss is evidence for the finish settlement, not an immediate drop.
    assert service.repo.ensure_user().listening_level == 3
    assert session.difficulty == 3


def test_two_failed_sessions_settle_a_drop_at_finish(db_session):
    service = build_service(db_session)
    service.repo.mark_onboarded(3)
    first = add_retell_session(service, ok=False)
    service.finish_session(first.id)
    assert service.repo.ensure_user().listening_level == 3

    second = add_retell_session(service, ok=False)
    service.finish_session(second.id)
    assert service.repo.ensure_user().listening_level == 2
    events = [
        row
        for row in service.repo.level_history()
        if row.dimension == "listening" and row.source == "auto"
    ]
    assert [(row.from_level, row.to_level, row.reason) for row in events] == [(3, 2, "retell_miss")]


def test_manual_adjustment_writes_the_manual_reason(db_session):
    service = build_service(db_session)
    service.repo.mark_onboarded(2)
    service.adjust_level("too_hard")
    event = service.repo.level_history()[0]
    assert (event.source, event.reason) == ("manual", "manual")


def test_recalibration_resets_both_levels_and_keeps_history(db_session):
    service = build_service(db_session)
    service.complete_onboard(3)
    service.repo.update_speaking_level(3)
    service.adjust_level("too_hard")
    history_before = len(service.repo.level_history())

    service.complete_onboard(1, recalibrate=True)
    user = service.repo.ensure_user()
    assert (user.listening_level, user.speaking_level) == (1, 1)
    event = service.repo.level_history()[0]
    assert (event.source, event.reason, event.from_level, event.to_level) == (
        "manual",
        "recalibrate",
        2,
        1,
    )
    # The audit trail keeps every earlier event; the new manual event restarts protection.
    assert len(service.repo.level_history()) == history_before + 1
    assert service.repo.manual_listening_protected() is True


def test_a_speaking_upgrade_stops_at_the_listening_level(db_session):
    service = build_service(db_session)
    service.repo.mark_onboarded(2)
    service.repo.update_speaking_level(2)
    for _ in range(2):
        session = add_expression_session(service, repeat_ok=True)
        service.finish_session(session.id)
    assert service.repo.ensure_user().speaking_level == 2


def test_manual_speaking_adjustment_is_capped_by_listening(db_session):
    service = build_service(db_session)
    service.repo.mark_onboarded(2)
    got = service.adjust_level("too_easy", dimension="speaking")
    assert got["speakingLevel"] == 2
    # Already at the listening level: another "too easy" must not pass it.
    got = service.adjust_level("too_easy", dimension="speaking")
    assert got["speakingLevel"] == 2
    events = [row for row in service.repo.level_history() if row.dimension == "speaking"]
    assert [(row.from_level, row.to_level, row.source, row.reason) for row in events] == [
        (1, 2, "manual", "manual")
    ]


def test_manual_speaking_too_hard_lowers_only_speaking(db_session):
    service = build_service(db_session)
    service.repo.mark_onboarded(3)
    got = service.adjust_level("too_hard", dimension="speaking")
    assert (got["level"], got["speakingLevel"]) == (3, 1)


def test_a_listening_drop_clamps_speaking_with_it(db_session):
    service = build_service(db_session)
    service.repo.mark_onboarded(3)
    service.repo.update_speaking_level(3)
    got = service.adjust_level("too_hard")
    assert (got["level"], got["speakingLevel"]) == (2, 2)
    events = [row for row in service.repo.level_history() if row.dimension == "speaking"]
    assert [(row.from_level, row.to_level, row.reason) for row in events] == [(3, 2, "auto_down")]


def add_retell_session(service, *, ok: bool):
    session = service.repo.insert_session(
        scenario_id=None, difficulty=service.repo.ensure_user().listening_level
    )
    service.repo.insert_turn(
        session_id=session.id, index=0, kind="listen_retell", transcript="x", retell_ok=ok
    )
    return session


def test_manual_listening_level_holds_until_three_conflicting_sessions(db_session):
    service = build_service(db_session)
    service.repo.mark_onboarded(3)
    service.adjust_level("too_hard")
    assert service.repo.ensure_user().listening_level == 2

    for _ in range(2):
        session = add_retell_session(service, ok=True)
        service.finish_session(session.id)
        assert service.repo.ensure_user().listening_level == 2

    third = add_retell_session(service, ok=True)
    service.finish_session(third.id)
    # Three good sessions contradict the manual down, so the automatic rule wins.
    assert service.repo.ensure_user().listening_level == 3


def test_manual_down_is_not_overturned_by_sessions_that_agree(db_session):
    service = build_service(db_session)
    service.repo.mark_onboarded(3)
    service.adjust_level("too_hard")

    for _ in range(3):
        session = add_retell_session(service, ok=False)
        service.finish_session(session.id)
        assert service.repo.ensure_user().listening_level == 2


def test_manual_up_is_overturned_after_three_failing_sessions(db_session):
    service = build_service(db_session)
    service.repo.mark_onboarded(1)
    service.adjust_level("too_easy")
    assert service.repo.ensure_user().listening_level == 2

    for _ in range(2):
        session = add_retell_session(service, ok=False)
        service.finish_session(session.id)
        assert service.repo.ensure_user().listening_level == 2

    third = add_retell_session(service, ok=False)
    service.finish_session(third.id)
    assert service.repo.ensure_user().listening_level == 1


def test_a_session_that_agrees_resets_the_conflict_streak(db_session):
    service = build_service(db_session)
    service.repo.mark_onboarded(3)
    service.adjust_level("too_hard")

    # Good, bad, good, good: only two consecutive conflicts, so the manual level holds.
    for ok in (True, False, True, True):
        session = add_retell_session(service, ok=ok)
        service.finish_session(session.id)
        assert service.repo.ensure_user().listening_level == 2


def miss_retell(service, session_id):
    return submit_full(
        service,
        session_id=session_id,
        kind="listen_retell",
        audio=FAKE_AUDIO,
        ext="wav",
        duration_ms=4000,
    )


def test_a_failed_retell_is_read_back_before_the_answer_turn(db_session):
    seed_scenarios(db_session)
    service = DrillService(
        Repo(db_session), WrongASR(), FakeAssessment(), FakeTTS(), FakeLLM(), hotwords=[]
    )
    session = service.start_session("daily.greeting")
    question = service.next_task(session.id)["promptText"]
    assert miss_retell(service, session.id)["retellOk"] is False

    task = service.next_task(session.id)
    assert task["kind"] == "repeat_after"
    assert task["promptText"] == question
    assert task["stage"] == "listen"

    reader = DrillService(
        Repo(db_session), EchoASR(question), FakeAssessment(), FakeTTS(), FakeLLM(), hotwords=[]
    )
    read = submit_full(
        reader,
        session_id=session.id,
        kind="repeat_after",
        audio=REAL_WAV,
        ext="wav",
        duration_ms=4000,
    )
    assert read["retellOk"] is True
    assert service.next_task(session.id)["kind"] == "speak_answer"


def test_a_failed_read_aloud_stays_before_the_answer_turn(db_session):
    seed_scenarios(db_session)
    service = DrillService(
        Repo(db_session), WrongASR(), FakeAssessment(), FakeTTS(), FakeLLM(), hotwords=[]
    )
    session = service.start_session("daily.greeting")
    question = service.next_task(session.id)["promptText"]
    miss_retell(service, session.id)

    wrong_reader = DrillService(
        Repo(db_session), WrongASR(), QuietAssessment(), FakeTTS(), FakeLLM(), hotwords=[]
    )
    read = submit_full(
        wrong_reader,
        session_id=session.id,
        kind="repeat_after",
        audio=REAL_WAV,
        ext="wav",
        duration_ms=4000,
    )
    assert read["retellOk"] is False
    task = service.next_task(session.id)
    assert task["kind"] == "repeat_after"
    assert task["stage"] == "listen"

    reader = DrillService(
        Repo(db_session), EchoASR(question), QuietAssessment(), FakeTTS(), FakeLLM(), hotwords=[]
    )
    submit_full(
        reader,
        session_id=session.id,
        kind="repeat_after",
        audio=REAL_WAV,
        ext="wav",
        duration_ms=4000,
    )
    assert service.next_task(session.id)["kind"] == "speak_answer"


def test_the_answer_card_never_repeats_the_question_after_a_retell_miss(db_session):
    seed_scenarios(db_session)
    service = DrillService(
        Repo(db_session), WrongASR(), FakeAssessment(), FakeTTS(), FakeLLM(), hotwords=[]
    )
    session = service.start_session("daily.greeting")
    question = service.next_task(session.id)["promptText"]
    miss_retell(service, session.id)
    reader = DrillService(
        Repo(db_session), EchoASR(question), QuietAssessment(), FakeTTS(), FakeLLM(), hotwords=[]
    )
    submit_full(
        reader,
        session_id=session.id,
        kind="repeat_after",
        audio=REAL_WAV,
        ext="wav",
        duration_ms=4000,
    )

    answerer = DrillService(
        Repo(db_session),
        EchoASR("No, I can handle it. Thanks."),
        FakeAssessment(),
        FakeTTS(),
        CaptureLLM(),
        hotwords=[],
    )
    result = submit_full(
        answerer,
        session_id=session.id,
        kind="speak_answer",
        audio=FAKE_AUDIO,
        ext="wav",
        duration_ms=4000,
    )
    assert result["repeatTarget"] is None
    assert service.next_task(session.id)["kind"] == "settle"


def test_the_listening_read_aloud_earns_no_chunk(db_session):
    seed_scenarios(db_session)
    service = DrillService(
        Repo(db_session), WrongASR(), FakeAssessment(), FakeTTS(), FakeLLM(), hotwords=[]
    )
    session = service.start_session("daily.greeting")
    question = service.next_task(session.id)["promptText"]
    miss_retell(service, session.id)
    reader = DrillService(
        Repo(db_session), EchoASR(question), QuietAssessment(), FakeTTS(), QuietLLM(), hotwords=[]
    )
    submit_full(
        reader,
        session_id=session.id,
        kind="repeat_after",
        audio=REAL_WAV,
        ext="wav",
        duration_ms=4000,
    )
    assert service.library()["due"] == []
    assert [(row.kind, row.key) for row in service.repo.list_weakness()] == [
        ("fluency", normalize_text(question))
    ]


def test_a_failed_read_aloud_adds_no_missing_chunk(db_session):
    seed_scenarios(db_session)
    service = DrillService(
        Repo(db_session), WrongASR(), FakeAssessment(), FakeTTS(), FakeLLM(), hotwords=[]
    )
    session = service.start_session("daily.greeting")
    question = service.next_task(session.id)["promptText"]
    miss_retell(service, session.id)
    wrong_reader = DrillService(
        Repo(db_session), WrongASR(), QuietAssessment(), FakeTTS(), QuietLLM(), hotwords=[]
    )
    submit_full(
        wrong_reader,
        session_id=session.id,
        kind="repeat_after",
        audio=REAL_WAV,
        ext="wav",
        duration_ms=4000,
    )
    assert [(row.kind, row.key, row.evidence_count) for row in service.repo.list_weakness()] == [
        ("fluency", normalize_text(question), 1)
    ]


def test_expression_stats_skip_the_listening_read_aloud(db_session):
    service = build_service(db_session)
    scenario = service.repo.find_scenario_by_slug("dev.standup")
    session = service.repo.insert_session(scenario_id=scenario.id, difficulty=2)
    service.repo.insert_turn(
        session_id=session.id, index=0, kind="listen_retell", transcript="x", retell_ok=False
    )
    service.repo.insert_turn(
        session_id=session.id,
        index=1,
        kind="repeat_after",
        transcript="question",
        retell_ok=True,
        target_text="question",
    )
    service.repo.insert_turn(
        session_id=session.id, index=2, kind="speak_answer", transcript="x", retell_ok=None
    )
    service.repo.update_session(session.id, status="completed", ended_at=naive_utcnow())

    assert service.repo.recent_expression_stats(2) == [
        ExpressionSession(blocking=0, repeats=0, adopted=0)
    ]


def test_transcript_correction_reopens_the_listening_gate(db_session):
    seed_scenarios(db_session)
    service = DrillService(
        Repo(db_session), WrongASR(), FakeAssessment(), FakeTTS(), FakeLLM(), hotwords=[]
    )
    session = service.start_session("daily.greeting")
    question = service.next_task(session.id)["promptText"]
    result = miss_retell(service, session.id)

    got = service.edit_transcript(result["turnId"], question)
    assert got["retellOk"] is True
    assert service.repo.find_turn(result["turnId"]).retell_ok is True
    assert service.next_task(session.id)["kind"] == "speak_answer"


def test_transcript_correction_updates_the_read_aloud_verdict(db_session):
    seed_scenarios(db_session)
    service = DrillService(
        Repo(db_session), WrongASR(), FakeAssessment(), FakeTTS(), FakeLLM(), hotwords=[]
    )
    session = service.start_session("daily.greeting")
    question = service.next_task(session.id)["promptText"]
    miss_retell(service, session.id)
    read = submit_full(
        service,
        session_id=session.id,
        kind="repeat_after",
        audio=REAL_WAV,
        ext="wav",
        duration_ms=4000,
    )
    assert read["retellOk"] is False

    got = service.edit_transcript(read["turnId"], question)
    assert got["retellOk"] is True
    assert service.next_task(session.id)["kind"] == "speak_answer"


def test_read_aloud_requires_every_content_word(db_session):
    seed_scenarios(db_session)
    service = DrillService(
        Repo(db_session), WrongASR(), FakeAssessment(), FakeTTS(), FakeLLM(), hotwords=[]
    )
    session = service.start_session("daily.greeting")
    service.next_task(session.id)
    target = "Sorry, I have a difficult bug."
    service.repo.update_session_prompt(session.id, target)
    service.repo.insert_turn(
        session_id=session.id,
        index=0,
        kind="listen_retell",
        transcript="x",
        retell_ok=False,
        target_text=target,
    )
    # 2 of 3 content words match, but bug -> bar changes the meaning: the gate must stay shut.
    near = DrillService(
        Repo(db_session),
        EchoASR("Sorry, I have a difficult bar."),
        QuietAssessment(),
        FakeTTS(),
        FakeLLM(),
        hotwords=[],
    )
    read = submit_full(
        near,
        session_id=session.id,
        kind="repeat_after",
        audio=REAL_WAV,
        ext="wav",
        duration_ms=4000,
    )
    assert read["retellOk"] is False
