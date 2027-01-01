import pytest

from app.adapters.asr import AudioASR
from app.adapters.errors import ProviderError
from app.settings import settings


@pytest.fixture(autouse=True)
def fake_api_key(monkeypatch):
    monkeypatch.setattr(settings, "asr_api_key", "test-key")


def test_sends_base64_audio_and_weighted_hotwords(monkeypatch):
    captured = {}

    class FakeResponse:
        status_code = 200

        @staticmethod
        def json():
            return {
                "sentence": {
                    "text": "deploy the readiness probe",
                    "words": [{"begin_time": 0, "end_time": 320, "text": "deploy"}],
                }
            }

    def fake_post(url, headers, json, timeout):  # noqa: A002
        captured["url"] = url
        captured["payload"] = json
        captured["auth"] = headers["Authorization"]
        return FakeResponse()

    monkeypatch.setattr("app.adapters.asr.httpx.post", fake_post)
    result = AudioASR().transcribe(b"fake-mp3", ext="mp3", hotwords=["readiness probe", "nginx"])

    assert result.text == "deploy the readiness probe"
    assert result.words == []
    assert captured["url"].endswith("/services/aigc/multimodal-generation/generation")
    assert captured["auth"] == "Bearer test-key"
    params = captured["payload"]["parameters"]
    assert params["vocabulary"] == {"readiness probe": 50, "nginx": 50}
    audio_data = captured["payload"]["input"]["messages"][0]["content"][0]["input_audio"]["data"]
    assert audio_data.startswith("data:audio/mp3;base64,")


def test_5xx_is_retryable(monkeypatch):
    class FakeResponse:
        status_code = 503
        text = "upstream busy"

        @staticmethod
        def json():
            return {}

    monkeypatch.setattr("app.adapters.asr.httpx.post", lambda *a, **k: FakeResponse())
    with pytest.raises(ProviderError) as info:
        AudioASR().transcribe(b"x", ext="mp3")
    assert info.value.retryable is True


def test_requests_english_only_recognition(monkeypatch):
    captured = {}

    class FakeResponse:
        status_code = 200

        @staticmethod
        def json():
            return {"sentence": {"text": "ok"}}

    def fake_post(url, headers, json, timeout):  # noqa: A002
        captured["payload"] = json
        return FakeResponse()

    monkeypatch.setattr("app.adapters.asr.httpx.post", fake_post)
    AudioASR().transcribe(b"x", ext="mp3")
    assert captured["payload"]["parameters"]["language_hints"] == ["en"]


def test_confidence_is_kept_when_the_vendor_reports_it(monkeypatch):
    class FakeResponse:
        status_code = 200

        @staticmethod
        def json():
            return {"sentence": {"text": "hello", "confidence": 0.72}}

    monkeypatch.setattr("app.adapters.asr.httpx.post", lambda *a, **k: FakeResponse())
    result = AudioASR().transcribe(b"x", ext="mp3")
    assert result.confidence == pytest.approx(0.72)


def test_confidence_stays_none_when_the_vendor_omits_it(monkeypatch):
    class FakeResponse:
        status_code = 200

        @staticmethod
        def json():
            return {"sentence": {"text": "hello"}}

    monkeypatch.setattr("app.adapters.asr.httpx.post", lambda *a, **k: FakeResponse())
    assert AudioASR().transcribe(b"x", ext="mp3").confidence is None
