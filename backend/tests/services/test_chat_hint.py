import pytest

from tests.services.test_chat_submit import StubLLM, build


class HintLLM(StubLLM):
    def __init__(self, text="I went to the park yesterday."):
        super().__init__([])
        self.text = text

    def json(self, system, user, schema):
        self.prompts.append(system)
        return schema.model_validate({"text": self.text})


def test_a_pressed_hint_returns_a_line_and_counts_it(db_session):
    service = build(db_session, llm=HintLLM())
    opened = service.open("roleplay", "daily.greeting")

    got = service.hint(opened["sessionId"])

    assert got["sayable"] == "I went to the park yesterday."
    stored = service.repo.find_chat(opened["sessionId"])
    assert stored.hint_used == 1
    # A hint is not a turn: the review must not read it as something the learner said.
    assert stored.turn_count == 0


def test_a_hint_that_is_not_sayable_is_rejected(db_session):
    service = build(db_session, llm=HintLLM(text="Yeah."))
    opened = service.open("roleplay", "daily.greeting")

    with pytest.raises(ValueError):
        service.hint(opened["sessionId"])
