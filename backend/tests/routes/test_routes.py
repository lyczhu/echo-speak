from app.deps import get_service
from app.main import app


class StubService:
    def settings_view(self):
        return {
            "level": 2,
            "speakingLevel": 1,
            "onboarded": True,
            "history": [],
            "spokenTodayMs": 0,
            "activeDaysLastWeek": 0,
        }


def test_settings_returns_the_stub(client):
    app.dependency_overrides[get_service] = lambda: StubService()
    try:
        assert client.get("/api/settings").json()["level"] == 2
    finally:
        app.dependency_overrides.clear()
