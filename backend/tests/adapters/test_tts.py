import pytest

from app.adapters import tts as tts_module
from app.adapters.errors import ProviderError
from app.adapters.tts import OnlineTTS, rate_to_percent


def test_maps_speed_to_relative_percent():
    assert rate_to_percent(1.0) == "+0%"
    assert rate_to_percent(0.9) == "-10%"
    assert rate_to_percent(0.75) == "-25%"


def test_a_failed_synthesis_is_a_provider_error(monkeypatch):
    class Broken:
        def __init__(self, *args, **kwargs):
            pass

        async def stream(self):
            raise RuntimeError("edge is down")
            yield b""

    async def no_sleep(_seconds):
        return None

    monkeypatch.setattr(tts_module, "ATTEMPTS", 1)
    monkeypatch.setattr(tts_module.asyncio, "sleep", no_sleep)
    monkeypatch.setattr(tts_module.edge_tts, "Communicate", Broken)

    with pytest.raises(ProviderError) as error:
        OnlineTTS().speak("hello")
    assert error.value.provider == "tts"
