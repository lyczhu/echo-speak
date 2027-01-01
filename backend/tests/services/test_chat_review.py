from app.db.chat_repo import ChatRepo
from app.db.models import Scenario, User, naive_utcnow
from app.services.chat_service import ChatService


class ReviewLLM:
    name = "llm"
    model = "llm"
    last_usage = None

    def __init__(self, items):
        self.items = items

    def json(self, system, user, schema):
        return schema.model_validate({"items": self.items})


def build(db_session, items):
    db_session.add(User(id="local", listening_level=2, speaking_level=2, profile={}))
    db_session.add(
        Scenario(
            slug="daily.greeting",
            domain="daily",
            role_prompt="r",
            goal="g",
            prompts=[],
            goal_points=[{"en": "say hello", "zh": "打招呼"}],
        )
    )
    db_session.commit()
    service = ChatService(ChatRepo(db_session), None, None, None, ReviewLLM(items))
    session = service.repo.open_chat(
        mode="roleplay",
        scenario_slug="daily.greeting",
        level=2,
        rate=0.9,
        goal_points=[{"en": "say hello", "zh": "打招呼"}],
        soft_limit_sec=180,
        hard_limit_sec=240,
        ends_at=naive_utcnow(),
    )
    service.repo.append_chat_turn(session.id, idx=0, role="ai", reply="Hey there.")
    service.repo.append_chat_turn(
        session.id, idx=1, role="user", transcript="I am go to park", utterance_id="u1"
    )
    return service, session.id


def test_close_returns_the_turn_list_and_marks_the_review_pending(db_session):
    service, session_id = build(db_session, [])
    got = service.close(session_id)
    assert got["reviewStatus"] == "pending"
    assert [row["role"] for row in got["turns"]] == ["ai", "user"]
    assert service.repo.find_chat(session_id).closed_at is not None


def test_closing_twice_does_not_restart_the_analysis(db_session):
    service, session_id = build(db_session, [])
    service.close(session_id)
    service.repo.update_chat(session_id, review_status="ready")
    assert service.close(session_id)["reviewStatus"] == "ready"


def test_store_review_writes_items_sentences_and_stats(db_session):
    service, session_id = build(
        db_session,
        [
            {
                "type": "grammar",
                "severity": "blocking",
                "span": "I am go",
                "sayable_version": "I went to the park yesterday",
                "advanced_version": "",
                "reason_zh": "时态不一致",
                "level_tag": "i",
            }
        ],
    )
    assert service.store_review(session_id) is True
    stored = service.repo.find_chat(session_id)
    assert stored.review_status == "ready"
    assert [item["span"] for item in stored.review_json["items"]] == ["I am go"]
    assert stored.review_json["stats"]["turns"] == 1
    assert stored.review_json["goal"]["done"] == 0


def test_a_coach_failure_marks_the_review_failed(db_session):
    class Dead:
        name = "llm"
        model = "llm"
        last_usage = None

        def json(self, system, user, schema):
            raise RuntimeError("down")

    service, session_id = build(db_session, [])
    service.llm = Dead()
    assert service.store_review(session_id) is False
    assert service.repo.find_chat(session_id).review_status == "failed"


def test_review_exposes_nothing_before_the_analysis_lands(db_session):
    service, session_id = build(db_session, [])
    got = service.review(session_id)
    assert got["reviewStatus"] == "none"
    assert got["review"] is None


def test_four_blocking_items_in_one_chat_drop_the_speaking_level(db_session):
    service, session_id = build(db_session, [])
    service.repo.update_speaking_level(2)
    service.settle_level(4, session_id=session_id)
    assert service.repo.ensure_user().speaking_level == 1


def test_a_clean_chat_leaves_the_level_alone(db_session):
    service, session_id = build(db_session, [])
    service.settle_level(0, session_id=session_id)
    assert service.repo.ensure_user().speaking_level == 2


def test_the_review_carries_a_timeline_and_an_empty_chunk_list(db_session):
    service, session_id = build(db_session, [])

    assert service.store_review(session_id) is True

    stored = service.repo.find_chat(session_id)
    assert stored.review_json["chunks"] == []
    assert [row["idx"] for row in stored.review_json["timeline"]] == [1]
