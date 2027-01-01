from app.db.chat_repo import ChatRepo
from app.db.models import Scenario, User
from app.services.chat_service import ChatService


class StubTTS:
    def speak(self, text, *, rate):
        return b"mp3", "audio/mpeg"


def build(db_session):
    db_session.add(User(id="local", listening_level=2, speaking_level=2, profile={}))
    db_session.add(
        Scenario(
            slug="daily.greeting",
            domain="daily",
            role_prompt="r",
            goal="g",
            prompts=[],
            goal_points=[],
        )
    )
    db_session.commit()
    service = ChatService(ChatRepo(db_session), None, None, StubTTS(), None)
    return service, service.open("roleplay", "daily.greeting")["sessionId"]


def test_one_tap_only_counts(db_session):
    service, session_id = build(db_session)
    got = service.report_confusion(session_id)
    assert got["slow"] is False
    assert got["rate"] == 0.9
    assert service.repo.find_chat(session_id).confusion_count == 1


def test_two_taps_slow_this_session_only(db_session):
    service, session_id = build(db_session)
    service.report_confusion(session_id)
    got = service.report_confusion(session_id)
    assert got["slow"] is True
    assert got["rate"] == 0.75
    # The persistent level is untouched: a chat is not a listening test.
    assert service.repo.ensure_user().listening_level == 2
    assert service.repo.ensure_user().speaking_level == 2


def test_a_third_tap_does_not_stack_another_drop(db_session):
    service, session_id = build(db_session)
    for _ in range(3):
        service.report_confusion(session_id)
    assert service.repo.find_chat(session_id).rate == 0.75
