"""Generate 1-3 English must-say points per scenario for roleplay goals.

The output is a diff against what the table already holds, so the points get read by a human
before they decide whether a task was completed. Run from backend/:
  uv run python -m scripts.gen_goal_points [--apply] [--slug daily.greeting]
"""

import argparse

from pydantic import BaseModel, Field

from app.adapters.llm import ChatLLM
from app.db.chat_repo import ChatRepo
from app.db.session import SessionLocal
from app.domain.drill import content_words

MAX_POINTS = 3
SYSTEM = """You design speaking goals for an English conversation role-play.

Given one scene, list the 1-3 things the learner must actually say for the task to count as done.
Each point is the learner's own words, not a description of the act: "hello, my name is Sam" is a
point, while "greet the neighbour" is not, because the learner never says "greet".
Keep the key words down to one or two per point, so any reasonable wording still covers it, and
give a Chinese gloss under 12 characters. Output JSON only:
{"items": [{"en": "hello and your name", "zh": "打招呼并自我介绍"}]}"""


class Points(BaseModel):
    items: list[dict] = Field(default_factory=list)


def clean_points(raw: list[dict]) -> list[dict]:
    out: list[dict] = []
    seen: set[str] = set()
    for row in raw or []:
        en = str(row.get("en") or "").strip()
        zh = str(row.get("zh") or "").strip()
        # The goal check matches content words, so a point carrying none ("how are you") or one
        # with no latin word can never be reached and would sit on the review as forever unmet.
        if not en or not zh or not content_words(en):
            continue
        if en.lower() in seen:
            continue
        seen.add(en.lower())
        out.append({"en": en, "zh": zh})
    return out[:MAX_POINTS]


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate scenario goal points.")
    parser.add_argument("--apply", action="store_true", help="write instead of only printing")
    parser.add_argument("--slug", default=None, help="limit to one scenario")
    args = parser.parse_args()

    llm = ChatLLM()
    db = SessionLocal()
    changed = 0
    try:
        repo = ChatRepo(db)
        scenarios = repo.list_scenarios()
        if args.slug:
            scenarios = [row for row in scenarios if row.slug == args.slug]
        for scenario in scenarios:
            got = llm.json(SYSTEM, f"{scenario.role_prompt}\nGoal: {scenario.goal}", Points)
            points = clean_points(got.items)
            current = list(scenario.goal_points or [])
            print(f"{scenario.slug}: {points}")
            if points != current:
                changed += 1
                if args.apply:
                    repo.set_chat_scenario_goal_points(scenario.slug, points)
    finally:
        db.close()
    suffix = " (written)" if args.apply else " (dry run; --apply to write)"
    print(f"{changed} scenarios differ{suffix}")


if __name__ == "__main__":
    main()
