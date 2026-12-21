from app.lib.cost import asr_cost, assessment_cost, llm_cost


def test_llm_cost_follows_the_token_price_table():
    # ¥2/M input + ¥8/M output, in micro-yuan per token.
    assert llm_cost(1000, 500) == 6000
    assert llm_cost(0, 0) == 0


def test_asr_cost_scales_with_clip_bytes():
    assert asr_cost(16_000) == 320
    assert asr_cost(0) == 0


def test_assessment_is_billed_per_call():
    assert assessment_cost() == 5000
