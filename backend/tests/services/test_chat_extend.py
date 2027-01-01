from datetime import timedelta

import pytest

from tests.services.test_chat_submit import build


def test_extending_moves_both_limits_and_the_deadline(db_session):
    service = build(db_session)
    opened = service.open("roleplay", "daily.greeting")

    got = service.extend(opened["sessionId"])

    stored = service.repo.find_chat(opened["sessionId"])
    assert got["softLimitSec"] == 300
    assert got["hardLimitSec"] == 360
    assert stored.extended is True
    assert stored.ends_at - stored.opened_at == timedelta(seconds=360)


def test_a_session_can_only_be_extended_once(db_session):
    service = build(db_session)
    opened = service.open("roleplay", "daily.greeting")
    service.extend(opened["sessionId"])

    with pytest.raises(ValueError):
        service.extend(opened["sessionId"])
