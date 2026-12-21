from datetime import timedelta

from app.adapters.types import ASRResult
from app.db.models import naive_utcnow
from app.db.repo import Repo
from app.db.seed import seed_scenarios
from app.services.drill_service import DrillService
from tests.services.test_drill_service import (
    FAKE_AUDIO,
    REAL_WAV,
    FakeASR,
    FakeTTS,
    QuietAssessment,
    QuietLLM,
    build_service,
    submit_full,
)


def blocking_feedback(turn_id: str) -> dict:
    return {
        "turn_id": turn_id,
        "type": "grammar",
        "severity": "blocking",
        "sayable_version": "I think it is fine.",
        "reason_zh": "x",
        "level_tag": "i",
        "show_in_repeat": False,
    }


def test_the_pool_limits_the_rotation(db_session):
    service = build_service(db_session)
    service.repo.update_scenario_pool(["job.self_intro", "job.ask_questions"])
    session = service.start_session()
    # Both unpracticed: the tie follows the product order, then the slug.
    assert service.repo.find_scenario_by_id(session.scenario_id).slug == "job.ask_questions"


def test_due_chunks_win_over_the_rotation(db_session):
    service = build_service(db_session)
    service.repo.update_scenario_pool(["daily.greeting", "dev.standup"])
    service.repo.upsert_chunk(
        text_en="Yesterday I finished the login page.",
        intent_zh="重说通过",
        scenario_slug="dev.standup",
    )
    session = service.start_session()
    assert service.repo.find_scenario_by_id(session.scenario_id).slug == "dev.standup"


def test_weakness_evidence_wins_over_an_unpracticed_scene(db_session):
    service = build_service(db_session)
    service.repo.update_scenario_pool(["daily.greeting", "dev.standup"])
    scenario = service.repo.find_scenario_by_slug("dev.standup")
    session = service.repo.insert_session(scenario_id=scenario.id, difficulty=2)
    turn = service.repo.insert_turn(
        session_id=session.id, index=0, kind="speak_answer", transcript="x"
    )
    service.repo.insert_feedback([blocking_feedback(turn.id)])

    assert service.next_scenario_preview()["reasonZh"] == "上次 1 处薄弱，先补"
    picked = service.start_session()
    assert service.repo.find_scenario_by_id(picked.scenario_id).slug == "dev.standup"


def test_the_longest_rest_wins_when_there_is_no_evidence(db_session):
    service = build_service(db_session)
    service.repo.update_scenario_pool(["daily.greeting", "daily.smalltalk"])
    service.start_session("daily.greeting")
    picked = service.start_session()
    assert service.repo.find_scenario_by_id(picked.scenario_id).slug == "daily.smalltalk"


def test_an_empty_pool_falls_back_to_every_scene(db_session):
    service = build_service(db_session)
    service.repo.update_scenario_pool([])
    preview = service.next_scenario_preview()
    assert preview["poolFallback"] is True
    assert preview["slug"] == "daily.greeting"
    assert preview["reasonZh"] == "还没练过"


def test_a_stale_pool_falls_back_to_every_scene(db_session):
    service = build_service(db_session)
    user = service.repo.ensure_user()
    user.profile = {**user.profile, "scenarioPool": ["gone.scene"]}
    db_session.commit()
    preview = service.next_scenario_preview()
    assert preview["poolFallback"] is True
    assert preview["slug"] == "daily.greeting"


def test_the_preview_counts_days_since_the_last_practice(db_session):
    service = build_service(db_session)
    service.repo.update_scenario_pool(["daily.greeting"])
    session = service.start_session("daily.greeting")
    service.repo.update_session(session.id, started_at=naive_utcnow() - timedelta(days=14))
    assert service.next_scenario_preview()["reasonZh"] == "14 天没练过"


def test_the_preview_names_due_chunks(db_session):
    service = build_service(db_session)
    service.repo.upsert_chunk(
        text_en="Nice to finally meet you.", intent_zh="重说通过", scenario_slug="daily.greeting"
    )
    preview = service.next_scenario_preview()
    assert preview["slug"] == "daily.greeting"
    assert preview["reasonZh"] == "有到期语块，先巩固"


def test_a_clean_repeat_tags_the_chunk_with_its_scene(db_session):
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
    assert service.repo.due_chunks()[0].scenario_slug == "dev.standup"


def test_onboard_stores_the_pool_and_settings_can_edit_it(db_session):
    service = build_service(db_session)
    service.complete_onboard(2, pool=["dev.standup", "bogus.scene"])
    assert service.repo.ensure_user().profile["scenarioPool"] == ["dev.standup"]

    got = service.update_scenario_pool(["daily.plans", "daily.plans"])
    assert got["scenarioPool"] == ["daily.plans"]

    view = service.settings_view()
    assert view["scenarioPool"] == ["daily.plans"]
    assert view["nextScenario"]["slug"] == "daily.plans"
    assert view["nextScenario"]["poolFallback"] is False
    assert all(row["titleEn"] for row in view["scenarios"])
