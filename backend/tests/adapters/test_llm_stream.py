from types import SimpleNamespace

import pytest

from app.adapters.errors import ProviderError
from app.adapters.llm import ChatLLM


def chunk(content=None, usage=None):
    return SimpleNamespace(
        choices=[SimpleNamespace(delta=SimpleNamespace(content=content))],
        usage=usage,
    )


class FakeCompletions:
    def __init__(self, pieces, error=None):
        self.pieces, self.error, self.kwargs = pieces, error, {}

    def create(self, **kwargs):
        self.kwargs = kwargs
        if self.error:
            raise self.error

        def iterate():
            yield from self.pieces

        return iterate()


class FakeClient:
    def __init__(self, pieces, error=None):
        self.completions = FakeCompletions(pieces, error)
        self.chat = SimpleNamespace(completions=self.completions)


def test_stream_yields_content_pieces_and_records_usage():
    llm = ChatLLM()
    llm._client = FakeClient(
        [
            chunk("Hel"),
            chunk("lo there"),
            chunk(usage=SimpleNamespace(prompt_tokens=120, completion_tokens=18)),
        ]
    )
    assert list(llm.stream("sys", [{"role": "user", "content": "hi"}])) == ["Hel", "lo there"]
    assert llm.last_usage == (120, 18)


def test_stream_passes_the_thinking_flag_through():
    llm = ChatLLM()
    llm._client = FakeClient([chunk("x")])
    list(llm.stream("sys", [{"role": "user", "content": "hi"}]))
    sent = llm._client.completions.kwargs
    assert sent["stream"] is True
    assert sent["extra_body"] == {"thinking": {"type": "disabled"}}


def test_stream_failure_becomes_a_provider_error():
    llm = ChatLLM()
    llm._client = FakeClient([], error=RuntimeError("socket closed"))
    with pytest.raises(ProviderError):
        list(llm.stream("sys", [{"role": "user", "content": "hi"}]))
