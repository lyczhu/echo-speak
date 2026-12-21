"""List-price estimates in micro-yuan (1e-6 CNY) for provider_log.cost_estimate.

Contract prices may differ; the table is the single place to adjust them.
"""

# deepseek-chat list price: ¥2 / M input tokens, ¥8 / M output tokens.
LLM_INPUT_PER_TOKEN = 2
LLM_OUTPUT_PER_TOKEN = 8
# ASR is billed per audio second (estimate ¥0.0003/s); clips are logged in bytes and a
# 128 kbps mp3 runs about 16 KB/s, so one byte costs ~0.02 micro-yuan.
ASR_PER_BYTE = 0.02
# Tencent SOE is billed per assessment call (estimate ¥0.005/call).
ASSESSMENT_PER_CALL = 5000


def llm_cost(prompt_tokens: int, completion_tokens: int) -> int:
    return prompt_tokens * LLM_INPUT_PER_TOKEN + completion_tokens * LLM_OUTPUT_PER_TOKEN


def asr_cost(audio_bytes: int) -> int:
    return int(audio_bytes * ASR_PER_BYTE)


def assessment_cost() -> int:
    return ASSESSMENT_PER_CALL
