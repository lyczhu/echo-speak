from app.adapters.errors import ProviderError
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


class BoomService:
    def submit_turn(self, **_kwargs):
        raise ProviderError("asr", "500", True, "down")


def test_a_provider_outage_is_a_503_with_a_readable_message(client):
    app.dependency_overrides[get_service] = lambda: BoomService()
    try:
        response = client.post(
            "/api/turns",
            files={"audio": ("clip.wav", b"x" * 2048, "audio/wav")},
            data={"sessionId": "s", "kind": "speak_answer", "durationMs": "300"},
        )
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 503
    assert response.json()["detail"] == "语音服务暂时不可用，请稍后再试"


class CaptureService:
    def __init__(self) -> None:
        self.kwargs: dict = {}

    def submit_turn(self, **kwargs) -> dict:
        self.kwargs = kwargs
        return {"ok": True}


def test_the_reading_flag_reaches_the_service(client):
    service = CaptureService()
    app.dependency_overrides[get_service] = lambda: service
    try:
        client.post(
            "/api/turns",
            files={"audio": ("clip.wav", b"x" * 2048, "audio/wav")},
            data={
                "sessionId": "s",
                "kind": "speak_answer",
                "durationMs": "300",
                "assisted": "true",
            },
        )
    finally:
        app.dependency_overrides.clear()
    # The client sends the flag as a form string, so it has to arrive as a real boolean.
    assert service.kwargs["assisted"] is True
