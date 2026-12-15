from types import SimpleNamespace

import httpx
import pytest
from openai import APIStatusError
from pydantic import BaseModel

from app.adapters.errors import ProviderError
from app.adapters.llm import DeepSeekLLM


class Answer(BaseModel):
    text: str


class FakeClient:
    def __init__(self, *contents: str) -> None:
        self.contents = list(contents)
        self.temperatures: list[float] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs) -> SimpleNamespace:
        self.temperatures.append(kwargs["temperature"])
        message = SimpleNamespace(content=self.contents.pop(0))
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


class BusyClient:
    def __init__(self, status: int) -> None:
        self.status = status
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs) -> None:
        request = httpx.Request("POST", "https://api.deepseek.com/chat/completions")
        raise APIStatusError(
            "upstream busy", response=httpx.Response(self.status, request=request), body=None
        )


def build(*contents: str) -> tuple[DeepSeekLLM, FakeClient]:
    llm = DeepSeekLLM()
    fake = FakeClient(*contents)
    llm._client = fake
    return llm, fake


def test_retries_once_with_zero_temperature():
    llm, fake = build("sorry, no json here", '{"text": "ok"}')
    assert llm.json("system", "user", Answer).text == "ok"
    assert fake.temperatures == [0.2, 0.0]


def test_extracts_json_surrounded_by_prose():
    llm, _ = build('Here you go: {"text": "ok"} -- done')
    assert llm.json("system", "user", Answer).text == "ok"


def test_invalid_output_twice_is_not_retryable():
    llm, _ = build("still not json", "{}")
    with pytest.raises(ProviderError) as info:
        llm.json("system", "user", Answer)
    assert info.value.code == "invalid-output"
    assert info.value.retryable is False


def test_http_status_keeps_its_retryable_flag():
    llm = DeepSeekLLM()
    llm._client = BusyClient(503)
    with pytest.raises(ProviderError) as info:
        llm.json("system", "user", Answer)
    assert info.value.code == "503"
    assert info.value.retryable is True
