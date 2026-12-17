from datetime import timedelta

from app.db.repo import Repo
from app.lib.time import local_day_start_utc


def test_today_counts_from_local_midnight(db_session):
    repo = Repo(db_session)
    session = repo.insert_session(scenario_id=None, difficulty=2)
    midnight = local_day_start_utc()
    repo.insert_turn(
        session_id=session.id,
        index=0,
        kind="listen_retell",
        audio_ms=1000,
        created_at=midnight - timedelta(minutes=1),
    )
    repo.insert_turn(
        session_id=session.id,
        index=1,
        kind="listen_retell",
        audio_ms=2000,
        created_at=midnight + timedelta(minutes=1),
    )
    # The last minutes of yesterday are not today's speaking time.
    assert repo.spoken_ms_today() == 2000


def test_active_days_follow_local_dates(db_session):
    repo = Repo(db_session)
    midnight = local_day_start_utc()
    before = repo.insert_session(scenario_id=None, difficulty=2)
    after = repo.insert_session(scenario_id=None, difficulty=2)
    repo.update_session(before.id, started_at=midnight - timedelta(minutes=5))
    repo.update_session(after.id, started_at=midnight + timedelta(minutes=5))
    # Late last night and early this morning are two days of practice, not one.
    assert repo.active_days_last_week() == 2
