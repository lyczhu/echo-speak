from types import SimpleNamespace

import httpx
import pytest
from openai import APIStatusError
from pydantic import BaseModel

from app.adapters.errors import ProviderError
from app.adapters.llm import ChatLLM
from app.settings import settings


class Answer(BaseModel):
    text: str


class FakeClient:
    def __init__(self, *contents: str) -> None:
        self.contents = list(contents)
        self.temperatures: list[float] = []
        self.calls: list[dict] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs) -> SimpleNamespace:
        self.temperatures.append(kwargs["temperature"])
        self.calls.append(kwargs)
        message = SimpleNamespace(content=self.contents.pop(0))
        return SimpleNamespace(
            choices=[SimpleNamespace(message=message)],
            usage=SimpleNamespace(prompt_tokens=10, completion_tokens=20),
        )


class BusyClient:
    def __init__(self, status: int) -> None:
        self.status = status
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs) -> None:
        request = httpx.Request("POST", "https://api.deepseek.com/chat/completions")
        raise APIStatusError(
            "upstream busy", response=httpx.Response(self.status, request=request), body=None
        )


def build(*contents: str) -> tuple[ChatLLM, FakeClient]:
    llm = ChatLLM()
    fake = FakeClient(*contents)
    llm._client = fake
    return llm, fake


def test_retries_once_with_zero_temperature():
    llm, fake = build("sorry, no json here", '{"text": "ok"}')
    assert llm.json("system", "user", Answer).text == "ok"
    assert fake.temperatures == [0.2, 0.0]


def test_usage_tokens_are_recorded_for_cost_accounting():
    llm, _ = build('{"text": "ok"}')
    llm.json("system", "user", Answer)
    assert llm.last_usage == (10, 20)


def test_thinking_is_switched_off_when_configured(monkeypatch):
    monkeypatch.setattr(settings, "llm_thinking", "disabled")
    llm, fake = build('{"text": "ok"}')
    llm.json("system", "user", Answer)
    assert fake.calls[0]["extra_body"] == {"thinking": {"type": "disabled"}}


def test_thinking_field_is_omitted_when_unset(monkeypatch):
    # Other OpenAI-compatible vendors reject or mishandle the field, so an empty setting has to
    # leave it out of the request entirely.
    monkeypatch.setattr(settings, "llm_thinking", "")
    llm, fake = build('{"text": "ok"}')
    llm.json("system", "user", Answer)
    assert "extra_body" not in fake.calls[0]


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
    llm = ChatLLM()
    llm._client = BusyClient(503)
    with pytest.raises(ProviderError) as info:
        llm.json("system", "user", Answer)
    assert info.value.code == "503"
    assert info.value.retryable is True
