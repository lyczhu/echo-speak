import json

from app.deps import get_chat_service
from app.main import app


def sse_events(body: str) -> list[tuple[str, dict]]:
    out = []
    for frame in body.strip().split("\n\n"):
        event, data = "", ""
        for line in frame.splitlines():
            if line.startswith("event: "):
                event = line[len("event: ") :]
            elif line.startswith("data: "):
                data = line[len("data: ") :]
        if event:
            out.append((event, json.loads(data)))
    return out


class StubChat:
    def __init__(self) -> None:
        self.edits: list[tuple[str, str]] = []

    def open(self, mode="roleplay", scenario_slug=None):
        return {"sessionId": "c1", "mode": mode, "vadStopMs": 900, "openingText": "Hey"}

    def submit(self, **kwargs):
        return {
            "turnId": "t1",
            "asr": {"text": "I am go", "confidence": 0.72},
            "events": [
                {"event": "asr", "data": {"text": "I am go", "confidence": 0.72}},
                {"event": "reply", "data": {"text": "Where to?", "audioUrl": "/api/tts?text=x"}},
                {"event": "turn_end", "data": {"turnId": "a1", "audioMs": 2200}},
            ],
            "turnCount": 1,
            "spokenMs": 2200,
            "reached": 1,
            "total": 2,
            "finished": False,
        }

    def mark_interrupted(self, session_id):
        return {"turnId": "a1", "transcript": "Half a se", "interrupted": True}

    def edit_turn(self, turn_id, text):
        self.edits.append((turn_id, text))
        return {"transcript": text, "transcriptEdited": True}

    def scenarios(self):
        return {
            "defaultSlug": "daily.greeting",
            "pool": [],
            "items": [{"slug": "daily.greeting", "reasonZh": "还没练过"}],
            "more": [],
        }

    def extend(self, session_id):
        return {
            "softLimitSec": 300,
            "hardLimitSec": 360,
            "endsAt": "2026-01-01T00:06:00Z",
            "extended": True,
        }

    def hint(self, session_id):
        return {"sayable": "I went to the park yesterday.", "reasonZh": "照着说这句就行"}


def install(stub):
    app.dependency_overrides[get_chat_service] = lambda: stub


def teardown():
    app.dependency_overrides.clear()


def test_open_returns_the_session(client):
    install(StubChat())
    try:
        assert client.post("/api/chat/sessions", json={"mode": "free"}).json()["mode"] == "free"
    finally:
        teardown()


def test_scenarios_route_lists_the_drawer(client):
    install(StubChat())
    try:
        got = client.get("/api/chat/scenarios").json()
    finally:
        teardown()
    assert got["defaultSlug"] == "daily.greeting"
    assert got["items"][0]["reasonZh"] == "还没练过"


def test_extend_route_returns_the_new_limits(client):
    install(StubChat())
    try:
        got = client.post("/api/chat/sessions/c1/extend").json()
    finally:
        teardown()
    assert (got["softLimitSec"], got["hardLimitSec"]) == (300, 360)


def test_hint_route_returns_the_sayable_line(client):
    install(StubChat())
    try:
        got = client.post("/api/chat/sessions/c1/hint").json()
    finally:
        teardown()
    assert got["sayable"] == "I went to the park yesterday."


def test_an_utterance_answers_with_event_stream(client):
    install(StubChat())
    try:
        response = client.post(
            "/api/chat/sessions/c1/utterances",
            files={"audio": ("clip.webm", b"x" * 2048, "audio/webm")},
            data={"utteranceId": "u1", "durationMs": "2200"},
        )
    finally:
        teardown()
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert [name for name, _ in sse_events(response.text)] == ["asr", "reply", "turn_end"]
    assert sse_events(response.text)[0][1]["confidence"] == 0.72


def test_a_bad_take_answers_plain_json_not_an_event_stream(client):
    class Empty:
        def submit(self, **_kwargs):
            raise ValueError("没有录到声音，请再说一次")

    install(Empty())
    try:
        response = client.post(
            "/api/chat/sessions/c1/utterances",
            files={"audio": ("clip.webm", b"x" * 2048, "audio/webm")},
            data={"utteranceId": "u1", "durationMs": "20"},
        )
    finally:
        teardown()
    assert response.status_code == 400
    assert response.json()["detail"] == "没有录到声音，请再说一次"


def test_the_interrupt_reaches_the_service(client):
    install(StubChat())
    try:
        got = client.post("/api/chat/sessions/c1/interrupt", json={"turnId": "a1"}).json()
    finally:
        teardown()
    assert got["interrupted"] is True


def test_a_transcript_correction_is_forwarded(client):
    stub = StubChat()
    install(stub)
    try:
        client.patch("/api/chat/turns/t1/transcript", json={"text": "I went home"})
    finally:
        teardown()
    assert stub.edits == [("t1", "I went home")]


def test_close_schedules_the_background_review(client, monkeypatch):
    scheduled: list[str] = []
    monkeypatch.setattr("app.routes.chat.review_chat_task", scheduled.append)

    class Closing:
        def close(self, session_id, **_kwargs):
            return {"turns": [], "reviewStatus": "pending"}

    app.dependency_overrides[get_chat_service] = lambda: Closing()
    try:
        assert client.post("/api/chat/sessions/c1/close").json()["reviewStatus"] == "pending"
    finally:
        app.dependency_overrides.clear()
    assert scheduled == ["c1"]


def test_review_returns_what_the_service_has(client):
    class Reviewed:
        def review(self, session_id):
            return {"reviewStatus": "none", "review": None, "turns": []}

    app.dependency_overrides[get_chat_service] = lambda: Reviewed()
    try:
        assert client.get("/api/chat/sessions/c1/review").json()["reviewStatus"] == "none"
    finally:
        app.dependency_overrides.clear()


def test_a_retake_is_forwarded(client):
    class Retaking:
        def retake(self, **kwargs):
            return {"passed": True, "score": 88, "item": {"done": True}}

    app.dependency_overrides[get_chat_service] = lambda: Retaking()
    try:
        got = client.post(
            "/api/chat/sessions/c1/retake",
            files={"audio": ("clip.wav", b"x" * 2048, "audio/wav")},
            data={"itemIndex": "0", "durationMs": "800"},
        ).json()
    finally:
        app.dependency_overrides.clear()
    assert got["passed"] is True


def test_recent_sessions_are_listed(client):
    class Recent:
        def recent(self, limit=10):
            return {"items": [{"sessionId": "c1", "turnCount": 9}]}

    app.dependency_overrides[get_chat_service] = lambda: Recent()
    try:
        assert client.get("/api/chat/sessions").json()["items"][0]["turnCount"] == 9
    finally:
        teardown()
