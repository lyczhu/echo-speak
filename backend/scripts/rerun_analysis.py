"""Rerun the coach on turns whose analysis failed at submit time.

Run from backend/: uv run python -m scripts.rerun_analysis [--limit N]
"""

import argparse

from sqlalchemy import select

from app.db.models import Turn
from app.db.repo import Repo
from app.db.session import SessionLocal
from app.deps import HOTWORDS, asr, assessment, llm, tts
from app.services.drill_service import DrillService


def main() -> None:
    parser = argparse.ArgumentParser(description="Rerun pending turn analysis.")
    parser.add_argument("--limit", type=int, default=0, help="max turns to rerun (0 = all)")
    args = parser.parse_args()

    db = SessionLocal()
    try:
        service = DrillService(Repo(db), asr, assessment, tts, llm, hotwords=HOTWORDS)
        statement = select(Turn.id).where(Turn.analyze_pending.is_(True)).order_by(Turn.created_at)
        if args.limit > 0:
            statement = statement.limit(args.limit)
        turn_ids = list(db.scalars(statement).all())
        done = 0
        for turn_id in turn_ids:
            if service.reanalyze_turn(turn_id):
                done += 1
                print(f"analyzed {turn_id}")
            else:
                print(f"still pending {turn_id}")
        print(f"{done}/{len(turn_ids)} turns analyzed")
    finally:
        db.close()


if __name__ == "__main__":
    main()
