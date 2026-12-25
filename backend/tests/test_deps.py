from app.deps import get_review_service, get_service


def test_drill_service_runs_without_hotwords(db_session):
    assert get_service(db_session).hotwords == []


def test_review_service_runs_without_hotwords(db_session):
    assert get_review_service(db_session).hotwords == []