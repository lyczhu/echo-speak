from sqlalchemy import select

from app.db.models import Scenario
from app.db.seed import GOAL_POINTS, SCENARIOS, seed_scenarios
from app.domain.drill import content_words


def test_every_scenario_has_proofread_points():
    assert {row["slug"] for row in SCENARIOS} == set(GOAL_POINTS)


def test_every_point_carries_a_key_word_that_no_sibling_point_shares():
    # A point with no content word can never be reached, and two points sharing one are covered by
    # a single mention, which would make the goal look more finished than it is.
    for slug, points in GOAL_POINTS.items():
        assert 1 <= len(points) <= 3, slug
        seen: set[str] = set()
        for point in points:
            words = content_words(point["en"])
            assert point["zh"], (slug, point["en"])
            assert words, (slug, point["en"])
            assert not words & seen, (slug, point["en"])
            seen |= words


def test_seeding_carries_the_points_onto_the_rows(db_session):
    seed_scenarios(db_session)
    row = db_session.scalar(select(Scenario).where(Scenario.slug == "daily.greeting"))
    assert row.goal_points == GOAL_POINTS["daily.greeting"]
