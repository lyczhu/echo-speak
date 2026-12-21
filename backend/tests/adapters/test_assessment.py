from app.adapters.assessment import chunks, normalize_soe, send_pace_seconds, signed_url
from app.settings import settings

# The reference signature is computed over these endpoint values, so they are pinned here rather
# than read from whatever .env the machine happens to have.
ENDPOINT = {
    "assessment_host": "soe.cloud.tencent.com",
    "assessment_path": "/soe/api",
    "assessment_engine": "16k_en",
}


def test_signature_matches_the_reference_vector(monkeypatch):
    for name, value in ENDPOINT.items():
        monkeypatch.setattr(settings, name, value)
    url = signed_url(
        secret_id="AKIDtest",
        secret_key="test-key",
        app_id="1300000000",
        ref_text="think",
        eval_mode=4,
        timestamp=1700000000,
        nonce=123456,
        voice_id="abc123",
    )
    assert url.startswith("wss://soe.cloud.tencent.com/soe/api/1300000000?")
    assert "signature=lsHs0CkPisbkBf1Hj0ZwbnYw%2FPU%3D" in url


def test_splits_pcm_into_40ms_frames():
    assert [len(c) for c in chunks(b"\x00" * 3000, 1280)] == [1280, 1280, 440]


def test_send_pace_is_configurable_and_never_zero(monkeypatch):
    monkeypatch.setattr(settings, "assessment_pace_ms", 20)
    assert send_pace_seconds() == 0.02
    monkeypatch.setattr(settings, "assessment_pace_ms", 40)
    assert send_pace_seconds() == 0.04
    # 0 drops the connection on long clips; the floor holds even if asked for less.
    monkeypatch.setattr(settings, "assessment_pace_ms", 0)
    assert send_pace_seconds() == 0.02


def test_maps_two_score_scales_onto_one_shape():
    result = normalize_soe(
        {
            "result": {
                "SuggestedScore": 80,
                "PronAccuracy": 0.62,
                "Words": [
                    {
                        "Word": "Think",
                        "PronAccuracy": 67.6,
                        "PhoneInfos": [
                            {"Phone": "s", "ReferencePhone": "th", "PronAccuracy": 0.11},
                            {"Phone": "ih", "ReferencePhone": "ih", "PronAccuracy": 0.92},
                        ],
                    }
                ],
            }
        }
    )
    assert result.overall == 80
    assert result.accuracy == 62
    assert result.words[0].word == "think"
    assert result.words[0].phonemes[0].expected == "th"
    assert result.words[0].phonemes[0].actual == "s"
    assert result.words[0].phonemes[0].score == 11


def test_sentence_mode_scores_are_already_percent():
    result = normalize_soe(
        {
            "result": {
                "SuggestedScore": 70.9,
                "PronAccuracy": 72.1,
                "Words": [
                    {
                        "Word": "Yesterday",
                        "PronAccuracy": 89.4,
                        "PhoneInfos": [{"Phone": "y", "ReferencePhone": "", "PronAccuracy": 95.1}],
                    }
                ],
            }
        }
    )
    assert result.accuracy == 72
    assert result.words[0].phonemes[0].score == 95
