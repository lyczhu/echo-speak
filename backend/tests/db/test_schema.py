from sqlalchemy import select

from app.db.models import Scenario, Turn
from app.db.seed import SCENARIOS, seed_scenarios
from app.domain.drill import pick_prompt


def test_scenario_seed_has_sixteen_unique_slugs(db_session):
    seed_scenarios(db_session)
    rows = db_session.scalars(select(Scenario)).all()
    assert len(rows) == 16
    assert len({row.slug for row in rows}) == 16


def test_turn_keeps_assessment_as_json(db_session):
    db_session.add(
        Turn(
            id="t1",
            session_id="s1",
            index=0,
            kind="repeat_after",
            target_text="I think so.",
            assessment={"overall": 71, "words": []},
        )
    )
    db_session.commit()
    row = db_session.get(Turn, "t1")
    assert row.assessment == {"overall": 71, "words": []}


def test_seed_is_idempotent(db_session):
    seed_scenarios(db_session)
    seed_scenarios(db_session)
    assert len(db_session.scalars(select(Scenario)).all()) == len(SCENARIOS)


def test_reseed_updates_changed_fields(db_session):
    seed_scenarios(db_session)
    row = db_session.scalars(select(Scenario).where(Scenario.slug == "dev.standup")).one()
    row.goal = "outdated"
    db_session.commit()
    seed_scenarios(db_session)
    assert db_session.get(Scenario, row.id).goal == next(
        item["goal"] for item in SCENARIOS if item["slug"] == "dev.standup"
    )
    expected = next(item for item in SCENARIOS if item["slug"] == "dev.standup")
    assert db_session.get(Scenario, row.id).prompts == expected.get("prompts", [])


def test_scenario_id_is_derived_from_slug(db_session):
    seed_scenarios(db_session)
    assert db_session.get(Scenario, "scenario:dev.standup") is not None


def test_every_scenario_has_three_prompts_per_level(db_session):
    seed_scenarios(db_session)
    for row in db_session.scalars(select(Scenario)).all():
        for level in (1, 2, 3):
            assert len([item for item in row.prompts if item["level"] == level]) >= 3
        for item in row.prompts:
            assert item["slots"], f"{row.slug} has a template without slots"


def test_pick_prompt_rotates_and_fills_slots():
    prompts = [
        {
            "level": 1,
            "template": "What did you do {when}?",
            "slots": {"when": ["yesterday", "today"]},
        },
        {
            "level": 1,
            "template": "{when}, what kept you busy?",
            "slots": {"when": ["yesterday", "today"]},
        },
    ]
    first, _ = pick_prompt(prompts, level=1, session_index=0)
    second, _ = pick_prompt(prompts, level=1, session_index=1)
    third, _ = pick_prompt(prompts, level=1, session_index=2)
    fourth, _ = pick_prompt(prompts, level=1, session_index=3)
    assert first == "What did you do yesterday?"
    assert second == "yesterday, what kept you busy?"
    assert third == "What did you do today?"
    assert fourth == "today, what kept you busy?"
