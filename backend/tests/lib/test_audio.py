from app.lib.audio import store_audio, to_pcm16k
from tests.helpers.wav import build_wav


def test_resamples_to_16k_mono_16bit():
    pcm = to_pcm16k(build_wav(8000, 1.0, 440), "wav")
    assert 30_000 < len(pcm) < 34_000


def test_stores_original_container():
    path, mime = store_audio(build_wav(16000, 0.2, 300), "wav")
    assert mime == "audio/wav"
    assert path.exists()
