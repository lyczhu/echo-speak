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


def spoken_turn(repo, session, index: int, days_ago: int, ms: int = 1000) -> None:
    repo.insert_turn(
        session_id=session.id,
        index=index,
        kind="listen_retell",
        audio_ms=ms,
        created_at=local_day_start_utc() - timedelta(days=days_ago) + timedelta(minutes=5),
    )


def test_streak_counts_consecutive_local_days(db_session):
    repo = Repo(db_session)
    session = repo.insert_session(scenario_id=None, difficulty=2)
    for index, days_ago in enumerate((0, 1, 2)):
        spoken_turn(repo, session, index, days_ago)
    assert repo.speaking_streak() == 3


def test_a_gap_breaks_the_streak(db_session):
    repo = Repo(db_session)
    session = repo.insert_session(scenario_id=None, difficulty=2)
    spoken_turn(repo, session, 0, 0)
    spoken_turn(repo, session, 1, 2)
    assert repo.speaking_streak() == 1


def test_a_day_not_yet_practised_keeps_yesterdays_streak(db_session):
    repo = Repo(db_session)
    session = repo.insert_session(scenario_id=None, difficulty=2)
    spoken_turn(repo, session, 0, 1)
    spoken_turn(repo, session, 1, 2)
    assert repo.speaking_streak() == 2


def test_silence_is_not_a_practice_day(db_session):
    repo = Repo(db_session)
    session = repo.insert_session(scenario_id=None, difficulty=2)
    spoken_turn(repo, session, 0, 0, ms=0)
    assert repo.speaking_streak() == 0
