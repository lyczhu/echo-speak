from app.adapters.tts import rate_to_percent


def test_maps_speed_to_relative_percent():
    assert rate_to_percent(1.0) == "+0%"
    assert rate_to_percent(0.9) == "-10%"
    assert rate_to_percent(0.75) == "-25%"
