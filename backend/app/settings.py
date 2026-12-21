from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    data_dir: Path = Path(".data")
    port: int = 8000

    # Secrecy fields are kept out of repr: pydantic prints every field value into the message of a
    # failed attribute lookup, which turns a typo in a test into a leaked credential.
    asr_api_key: str = Field(default="", repr=False)
    asr_spare_api_key: str = Field(default="", repr=False)
    llm_api_key: str = Field(default="", repr=False)

    assessment_app_id: str = ""
    assessment_secret_id: str = Field(default="", repr=False)
    assessment_secret_key: str = Field(default="", repr=False)

    asr_base_url: str = "https://token-plan.cn-beijing.maas.aliyuncs.com/api/v1"
    asr_path: str = "/services/aigc/multimodal-generation/generation"
    asr_model: str = "qwen-audio-3.0-asr-flash"
    asr_hotword_weight: int = 50

    llm_base_url: str = "https://api.deepseek.com"
    llm_model: str = "deepseek-flash"
    # The upstream keeps thinking on by default and that is what makes a short rewrite call take
    # seconds: reasoning tokens are billed as output and cost five times the latency. An empty
    # value omits the field, which is what vendors without this parameter need.
    llm_thinking: str = "disabled"

    # Inputs to the adapter's own protocol, not a vendor switch: pointing these at another
    # service would need a new adapter, because signature, framing and response fields differ.
    assessment_host: str = "soe.cloud.tencent.com"
    assessment_path: str = "/soe/api"
    assessment_engine: str = "16k_en"
    # Send pace between 40 ms audio frames; 20 ms scores identically in half the wall time.
    assessment_pace_ms: int = 20

    tts_voice: str = "en-US-AriaNeural"

    def require(self, name: str) -> str:
        """Fail at the call site, not at import time: a missing key for an unused
        provider must not stop the app from booting."""
        value = getattr(self, name)
        if not value:
            raise RuntimeError(f"missing setting {name.upper()}; copy .env.example to .env")
        return value


settings = Settings()
