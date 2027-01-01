import json
from collections.abc import Iterator

from openai import APIStatusError, OpenAI
from pydantic import BaseModel

from app.adapters.errors import ProviderError, to_provider_error
from app.settings import settings

TIMEOUT_SECONDS = 30


class ChatLLM:
    name = "llm"

    def __init__(self) -> None:
        self.model = settings.llm_model
        # Sent only when configured: the field is vendor-specific, so an empty setting has to keep
        # it out of the request for other OpenAI-compatible endpoints.
        self.extra_body = (
            {"thinking": {"type": settings.llm_thinking}} if settings.llm_thinking else {}
        )
        self._client: OpenAI | None = None
        # Tokens of the last successful call, for cost accounting by the caller.
        self.last_usage: tuple[int, int] | None = None

    @property
    def client(self) -> OpenAI:
        # Adapters are built at import time, so the key is read on the first call: a missing
        # key only breaks the feature that needs it, not app startup.
        if self._client is None:
            self._client = OpenAI(
                api_key=settings.require("llm_api_key"),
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
                    **({"extra_body": self.extra_body} if self.extra_body else {}),
                )
                content = resp.choices[0].message.content or ""
                usage = getattr(resp, "usage", None)
                if usage is not None:
                    self.last_usage = (
                        int(getattr(usage, "prompt_tokens", 0) or 0),
                        int(getattr(usage, "completion_tokens", 0) or 0),
                    )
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

    def stream(
        self, system: str, messages: list[dict], *, temperature: float = 0.7
    ) -> Iterator[str]:
        """Streaming and JSON mode are mutually exclusive upstream, so the conversation reply is
        plain text and the correction hint travels in a trailing marker the caller strips."""
        try:
            resp = self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "system", "content": system}, *messages],
                temperature=temperature,
                stream=True,
                **({"extra_body": self.extra_body} if self.extra_body else {}),
            )
            for event in resp:
                usage = getattr(event, "usage", None)
                if usage is not None:
                    self.last_usage = (
                        int(getattr(usage, "prompt_tokens", 0) or 0),
                        int(getattr(usage, "completion_tokens", 0) or 0),
                    )
                choices = getattr(event, "choices", None) or []
                piece = (getattr(choices[0].delta, "content", None) if choices else None) or ""
                if piece:
                    yield piece
        except Exception as exc:  # noqa: BLE001
            if isinstance(exc, ProviderError):
                raise
            raise to_provider_error(
                "llm", {"code": "stream-failed", "message": str(exc)[:300]}
            ) from exc
