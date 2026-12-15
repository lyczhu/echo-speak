import json

from openai import APIStatusError, OpenAI
from pydantic import BaseModel

from app.adapters.errors import to_provider_error
from app.settings import settings

TIMEOUT_SECONDS = 30


class DeepSeekLLM:
    name = "llm"

    def __init__(self) -> None:
        self.model = settings.llm_model
        self._client: OpenAI | None = None

    @property
    def client(self) -> OpenAI:
        # Adapters are built at import time, so the key is read on the first call: a missing
        # key only breaks the feature that needs it, not app startup.
        if self._client is None:
            self._client = OpenAI(
                api_key=settings.require("deepseek_api_key"),
                base_url=settings.llm_base_url,
                timeout=TIMEOUT_SECONDS,
            )
        return self._client

    def json(self, system: str, user: str, schema: type[BaseModel]) -> BaseModel:
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        for attempt, temperature in enumerate((0.2, 0.0)):
            try:
                resp = self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    temperature=temperature,
                    response_format={"type": "json_object"},
                )
                content = resp.choices[0].message.content or ""
                start, end = content.find("{"), content.rfind("}")
                if start == -1 or end <= start:
                    raise ValueError(f"no JSON object in response: {content[:200]}")
                return schema.model_validate(json.loads(content[start : end + 1]))
            except APIStatusError as exc:
                if attempt == 1:
                    raise to_provider_error(
                        "llm", {"status": exc.status_code, "message": str(exc)[:300]}
                    ) from exc
            except Exception as exc:  # noqa: BLE001
                if attempt == 1:
                    raise to_provider_error(
                        "llm", {"code": "invalid-output", "message": str(exc)[:300]}
                    ) from exc
        raise AssertionError("unreachable")
