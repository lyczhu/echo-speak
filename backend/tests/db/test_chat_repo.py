from datetime import datetime

import pytest

from app.db.chat_repo import ChatRepo
from app.db.models import Scenario

OPENS_AT = datetime(2026, 12, 27, 10, 0, 0)


@pytest.fixture
def chat_repo(db_session):
    db_session.add(
        Scenario(
            slug="daily.greeting",
            domain="daily",
            role_prompt="A neighbour.",
            goal="打招呼",
            prompts=[],
            goal_points=[{"en": "say hello", "zh": "打招呼"}],
        )
    )
    db_session.commit()
    return ChatRepo(db_session)


def open_free(chat, **override):
    fields = {
        "mode": "free",
        "scenario_slug": None,
        "level": 1,
        "rate": 0.75,
        "goal_points": [],
        "soft_limit_sec": 300,
        "hard_limit_sec": 300,
        "ends_at": OPENS_AT.replace(minute=5),
    }
    fields.update(override)
    return chat.open_chat(**fields)


def test_open_chat_freezes_limits(chat_repo):
    session = open_free(
        chat_repo,
        mode="roleplay",
        scenario_slug="daily.greeting",
        level=2,
        rate=0.9,
        soft_limit_sec=180,
        hard_limit_sec=240,
    )
    got = chat_repo.find_chat(session.id)
    assert (got.soft_limit_sec, got.hard_limit_sec, got.review_status) == (180, 240, "none")
    assert (got.level, got.rate, got.mode) == (2, 0.9, "roleplay")
    assert got.ends_at == OPENS_AT.replace(minute=5)


def test_update_chat_writes_only_the_given_fields(chat_repo):
    session = open_free(chat_repo)
    chat_repo.update_chat(session.id, review_status="pending", turn_count=3)
    got = chat_repo.find_chat(session.id)
    assert (got.review_status, got.turn_count, got.spoken_ms) == ("pending", 3, 0)


def test_chat_turns_keep_idx_order(chat_repo):
    session = open_free(chat_repo)
    chat_repo.append_chat_turn(session.id, idx=0, role="ai", reply="Hi")
    chat_repo.append_chat_turn(session.id, idx=1, role="user", transcript="hey", utterance_id="u1")
    assert [turn.role for turn in chat_repo.chat_turns(session.id)] == ["ai", "user"]


def test_update_chat_turn_patch_lands(chat_repo):
    session = open_free(chat_repo)
    turn = chat_repo.append_chat_turn(session.id, idx=0, role="ai", reply="half a sentence")
    chat_repo.update_chat_turn(turn.id, interrupted=True)
    assert chat_repo.chat_turns(session.id)[0].interrupted is True


def test_get_chat_turn_reads_one_row(chat_repo):
    session = open_free(chat_repo)
    turn = chat_repo.append_chat_turn(session.id, idx=0, role="ai", reply="Hi")
    assert chat_repo.get_chat_turn(turn.id).session_id == session.id
    assert chat_repo.get_chat_turn("missing") is None


def test_utterance_lookup_is_scoped_to_the_session(chat_repo):
    a = open_free(chat_repo)
    b = open_free(chat_repo)
    chat_repo.append_chat_turn(a.id, idx=1, role="user", utterance_id="u1")
    assert chat_repo.find_chat_turn_by_utterance(a.id, "u1") is not None
    assert chat_repo.find_chat_turn_by_utterance(b.id, "u1") is None


def test_goal_points_update_reaches_every_matching_row(chat_repo):
    assert chat_repo.set_chat_scenario_goal_points("daily.greeting", [{"en": "x", "zh": "甲"}]) == 1
    assert chat_repo.set_chat_scenario_goal_points("nope", []) == 0
    assert chat_repo.find_scenario_by_slug("daily.greeting").goal_points == [
        {"en": "x", "zh": "甲"}
    ]


def test_confusion_counter_accumulates(chat_repo):
    session = open_free(chat_repo)
    assert chat_repo.bump_chat_confusion(session.id) == 1
    assert chat_repo.bump_chat_confusion(session.id) == 2


def test_recent_sessions_are_newest_first(chat_repo):
    first = open_free(chat_repo)
    second = open_free(chat_repo, mode="roleplay", scenario_slug="daily.greeting")
    chat_repo.update_chat(first.id, opened_at=OPENS_AT)
    chat_repo.update_chat(second.id, opened_at=OPENS_AT.replace(second=30))
    assert [row.id for row in chat_repo.list_chat_sessions()] == [second.id, first.id]


def test_chat_rows_never_reach_the_drill_tables(chat_repo):
    session = open_free(chat_repo)
    chat_repo.append_chat_turn(session.id, idx=1, role="user", transcript="hey", utterance_id="u1")
    assert chat_repo.count_turns(session.id) == 0
    assert chat_repo.list_chat_sessions()[0].id == session.id
