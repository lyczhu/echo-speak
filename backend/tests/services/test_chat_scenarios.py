from app.db.chat_repo import ChatRepo
from app.db.seed import seed_scenarios
from app.services.chat_service import ChatService
from tests.services.test_chat_service import FakeASR, FakeLLM, FakeTTS


def build(db_session) -> ChatService:
    seed_scenarios(db_session)
    return ChatService(ChatRepo(db_session), FakeASR(), None, FakeTTS(), FakeLLM())


def test_the_drawer_keeps_the_pool_first_and_folds_the_rest(db_session):
    service = build(db_session)
    service.repo.update_scenario_pool(["daily.greeting", "dev.standup"])

    got = service.scenarios()

    assert [row["slug"] for row in got["items"]] == ["daily.greeting", "dev.standup"]
    assert got["defaultSlug"] == "daily.greeting"
    assert got["pool"] == ["daily.greeting", "dev.standup"]
    assert "daily.smalltalk" in {row["slug"] for row in got["more"]}
    assert "daily.greeting" not in {row["slug"] for row in got["more"]}


def test_a_card_carries_the_role_the_goal_and_the_challenge(db_session):
    service = build(db_session)

    got = service.scenarios()
    card = next(row for row in got["items"] if row["slug"] == "daily.greeting")

    assert card["roleZh"]
    assert card["goalZh"] == "打招呼与自我介绍"
    assert card["challengePoints"][0]["en"]
    assert card["reasonZh"] == "还没练过"


def test_an_unset_pool_lists_every_scene_at_once(db_session):
    service = build(db_session)
    service.repo.update_scenario_pool([])

    got = service.scenarios()

    assert len(got["items"]) == 16
    assert got["more"] == []
    assert got["defaultSlug"] == got["items"][0]["slug"]
