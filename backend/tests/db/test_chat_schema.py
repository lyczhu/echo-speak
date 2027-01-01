from sqlalchemy import select

from app.db.models import ChatSession, ChatTurn, Scenario


def test_chat_tables_exist(db_session):
    db_session.add(
        Scenario(
            slug="s",
            domain="daily",
            role_prompt="r",
            goal="g",
            goal_points=[{"en": "x", "zh": "甲"}],
        )
    )
    db_session.commit()
    row = db_session.scalar(select(Scenario).where(Scenario.slug == "s"))
    assert row.goal_points == [{"en": "x", "zh": "甲"}]


def test_chat_session_defaults(db_session):
    session = ChatSession(
        mode="roleplay",
        scenario_slug="s",
        level=2,
        rate=0.9,
        goal_points=[],
        soft_limit_sec=180,
        hard_limit_sec=240,
    )
    db_session.add(session)
    db_session.commit()
    got = db_session.get(ChatSession, session.id)
    assert (got.turn_count, got.spoken_ms, got.confusion_count) == (0, 0, 0)
    assert got.review_status == "none"
    assert got.user_id == "local"
    assert got.extended is False
    assert got.hint_used == 0


def test_chat_turn_is_ordered_by_idx(db_session):
    session = ChatSession(
        mode="free",
        level=1,
        rate=0.75,
        goal_points=[],
        soft_limit_sec=300,
        hard_limit_sec=300,
    )
    db_session.add(session)
    db_session.commit()
    db_session.add_all(
        [
            ChatTurn(session_id=session.id, idx=1, role="user", transcript="hi", utterance_id="u1"),
            ChatTurn(session_id=session.id, idx=0, role="ai", reply="Hey there"),
        ]
    )
    db_session.commit()
    rows = db_session.scalars(
        select(ChatTurn).where(ChatTurn.session_id == session.id).order_by(ChatTurn.idx)
    ).all()
    assert [row.role for row in rows] == ["ai", "user"]
    assert rows[0].interrupted is False
