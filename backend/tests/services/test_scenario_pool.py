from datetime import timedelta

from app.adapters.types import ASRResult
from app.db.chat_repo import ChatRepo
from app.db.models import naive_utcnow
from app.db.repo import Repo
from app.db.seed import seed_scenarios
from app.services.chat_service import ChatService
from app.services.drill_service import DrillService
from tests.services.test_chat_service import FakeASR, FakeLLM, FakeTTS
from tests.services.test_drill_service import (
    FAKE_AUDIO,
    REAL_WAV,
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


def test_weakness_evidence_surfaces_when_the_scene_comes_round(db_session):
    service = build_service(db_session)
    service.repo.update_scenario_pool(["daily.greeting", "dev.standup"])
    greeting = service.start_session("daily.greeting")
    service.repo.update_session(greeting.id, started_at=naive_utcnow() - timedelta(days=3))
    standup = service.start_session("dev.standup")
    service.repo.update_session(standup.id, started_at=naive_utcnow() - timedelta(days=5))
    turn = service.repo.insert_turn(
        session_id=standup.id, index=0, kind="speak_answer", transcript="x"
    )
    service.repo.insert_feedback([blocking_feedback(turn.id)])

    # The scene left alone the longest is the one due for a turn, and its evidence explains why.
    preview = service.next_scenario_preview()
    assert preview["slug"] == "dev.standup"
    assert preview["reasonZh"] == "上次 1 处薄弱，先补"
    picked = service.start_session()
    assert service.repo.find_scenario_by_id(picked.scenario_id).slug == "dev.standup"


def test_roleplay_counts_as_practice_towards_the_rotation(db_session):
    seed_scenarios(db_session)
    repo = Repo(db_session)
    service = ChatService(ChatRepo(db_session), FakeASR(), None, FakeTTS(), FakeLLM())
    # A due chunk is what pinned this scene to the top of the ranking before roleplay was counted.
    repo.upsert_chunk(
        text_en="My laptop keeps crashing.",
        intent_zh="描述麻烦并求助",
        scenario_slug="daily.problem",
    )

    opened = [service.open("roleplay")["scenarioSlug"] for _ in range(3)]
    assert len(set(opened)) == 3


def test_every_scene_comes_back_ranked_with_its_evidence(db_session):
    service = build_service(db_session)
    pool = ["daily.greeting", "daily.smalltalk", "dev.standup"]
    service.repo.update_scenario_pool(pool)
    service.start_session("dev.standup")

    ranked = service.repo.rank_scenarios(pool)

    # The two untouched scenes come back in slug order; the one just practiced trails them.
    assert [row.slug for row, _ in ranked] == ["daily.greeting", "daily.smalltalk", "dev.standup"]
    assert ranked[0][1]["lastPracticedAt"] is None
    assert ranked[-1][1]["lastPracticedAt"] is not None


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
