from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    data_dir: Path = Path(".data")
    port: int = 8000

    qwen_api_key: str = ""
    siliconflow_api_key: str = ""
    deepseek_api_key: str = ""

    tencent_app_id: str = ""
    tencent_secret_id: str = ""
    tencent_secret_key: str = ""

    asr_base_url: str = "https://token-plan.cn-beijing.maas.aliyuncs.com/api/v1"
    asr_model: str = "qwen-audio-3.0-asr-flash"
    asr_hotword_weight: int = 50

    llm_base_url: str = "https://api.deepseek.com"
    llm_model: str = "deepseek-flash"

    def require(self, name: str) -> str:
        """Fail at the call site, not at import time: a missing key for an unused
        provider must not stop the app from booting."""
        value = getattr(self, name)
        if not value:
            raise RuntimeError(f"missing setting {name.upper()}; copy .env.example to .env")
        return value


settings = Settings()
