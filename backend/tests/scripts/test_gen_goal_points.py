from app.db.chat_repo import ChatRepo
from app.db.models import Scenario
from scripts.gen_goal_points import clean_points


def test_points_are_capped_and_normalised():
    raw = [
        {"en": " say hello ", "zh": " 打招呼 "},
        {"en": "say where you live", "zh": "说住处"},
        {"en": "ask about the week", "zh": "问近况"},
        {"en": "talk about weather", "zh": "聊天气"},
    ]
    assert clean_points(raw) == [
        {"en": "say hello", "zh": "打招呼"},
        {"en": "say where you live", "zh": "说住处"},
        {"en": "ask about the week", "zh": "问近况"},
    ]


def test_points_without_english_or_a_gloss_are_dropped():
    raw = [{"en": "", "zh": "空"}, {"en": "say hello", "zh": ""}, {"en": "你好", "zh": "中文不算"}]
    assert clean_points(raw) == []


def test_a_point_without_content_words_is_dropped():
    # "how are you" is all function words, so the goal check could never mark it reached.
    assert clean_points([{"en": "how are you", "zh": "问近况"}]) == []


def test_a_repeated_point_is_kept_once():
    raw = [{"en": "Say hello", "zh": "打招呼"}, {"en": "say hello", "zh": "打招呼"}]
    assert clean_points(raw) == [{"en": "Say hello", "zh": "打招呼"}]


def test_apply_writes_the_points_to_the_scenario(db_session):
    db_session.add(
        Scenario(slug="daily.greeting", domain="daily", role_prompt="r", goal="g", prompts=[])
    )
    db_session.commit()
    ChatRepo(db_session).set_chat_scenario_goal_points(
        "daily.greeting", [{"en": "say hello", "zh": "打招呼"}]
    )
    stored = ChatRepo(db_session).find_scenario_by_slug("daily.greeting")
    assert stored.goal_points == [{"en": "say hello", "zh": "打招呼"}]
