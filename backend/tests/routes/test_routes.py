from types import SimpleNamespace

from app.adapters.errors import ProviderError
from app.deps import get_review_service, get_service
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
        return {"ok": True, "analyzePending": False, "turnId": "t"}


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


def test_a_pending_turn_schedules_background_analysis(client, monkeypatch):
    scheduled: list[str] = []
    monkeypatch.setattr("app.routes.drill.analyze_turn_task", scheduled.append)

    class PendingService:
        def submit_turn(self, **kwargs) -> dict:
            return {"analyzePending": True, "turnId": "t1"}

    app.dependency_overrides[get_service] = lambda: PendingService()
    try:
        response = client.post(
            "/api/turns",
            files={"audio": ("clip.wav", b"x" * 2048, "audio/wav")},
            data={"sessionId": "s", "kind": "speak_answer", "durationMs": "300"},
        )
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 200
    assert scheduled == ["t1"]


class EmptyQueue:
    def next_chunk(self):
        return {"done": True, "remaining": 0}


def test_review_reports_an_empty_queue(client):
    app.dependency_overrides[get_review_service] = lambda: EmptyQueue()
    try:
        assert client.get("/api/review/next").json() == {"done": True, "remaining": 0}
    finally:
        app.dependency_overrides.clear()


class CaptureReview:
    def __init__(self) -> None:
        self.kwargs: dict = {}

    def submit_turn(self, **kwargs) -> dict:
        self.kwargs = kwargs
        return {
            "retellOk": True,
            "feedback": [],
            "remaining": 0,
            "analyzePending": False,
            "turnId": "t",
        }


def test_the_review_form_reaches_the_service(client):
    service = CaptureReview()
    app.dependency_overrides[get_review_service] = lambda: service
    try:
        response = client.post(
            "/api/review/turns",
            files={"audio": ("clip.wav", b"x" * 2048, "audio/wav")},
            data={"chunkId": "c1", "durationMs": "1200"},
        )
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 200
    assert service.kwargs["chunk_id"] == "c1"
    assert service.kwargs["duration_ms"] == 1200
    assert service.kwargs["audio"] == b"x" * 2048
    assert service.kwargs["ext"] == "wav"


class RejectingReview:
    def submit_turn(self, **_kwargs):
        raise ValueError("没有录到声音，请再说一次")


def test_a_rejected_review_take_is_a_400(client):
    app.dependency_overrides[get_review_service] = lambda: RejectingReview()
    try:
        response = client.post(
            "/api/review/turns",
            files={"audio": ("clip.wav", b"x" * 2048, "audio/wav")},
            data={"chunkId": "c1", "durationMs": "1200"},
        )
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 400
    assert response.json()["detail"] == "没有录到声音，请再说一次"


class CaptureSession:
    def __init__(self) -> None:
        self.slug: str | None = "unset"

    def start_session(self, slug: str | None = "unset") -> SimpleNamespace:
        self.slug = slug
        return SimpleNamespace(id="s1", difficulty=2)


def test_a_session_without_a_slug_leaves_the_scene_choice_to_the_server(client):
    service = CaptureSession()
    app.dependency_overrides[get_service] = lambda: service
    try:
        response = client.post("/api/sessions", json={})
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 200
    assert response.json() == {"sessionId": "s1", "difficulty": 2}
    assert service.slug is None
