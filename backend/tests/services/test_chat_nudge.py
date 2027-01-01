from app.adapters.errors import ProviderError
from tests.services.test_chat_submit import StubLLM, build


class ScriptedLLM(StubLLM):
    def __init__(self, texts):
        super().__init__([])
        self.texts = list(texts)
        self.users: list[str] = []

    def json(self, system, user, schema):
        self.prompts.append(system)
        self.users.append(user)
        return schema.model_validate({"text": self.texts.pop(0)})


class BrokenLLM(ScriptedLLM):
    def __init__(self):
        super().__init__([])

    def json(self, system, user, schema):
        raise ProviderError("llm", "boom", True, "down")


def test_a_nudge_asks_something_shorter(db_session):
    llm = ScriptedLLM(
        [
            "Hi! I am Sam, your new neighbour. What did you do today?",
            "What did you do?",
        ]
    )
    service = build(db_session, llm=llm)
    opened = service.open("roleplay", "daily.greeting")

    got = service.nudge(opened["sessionId"])

    assert got["text"] == "What did you do?"
    assert got["audioUnavailable"] is False
    # A nudge is played, not stored: it must not become a turn or reach the review.
    stored = service.repo.find_chat(opened["sessionId"])
    assert stored.turn_count == 0
    assert all(
        turn.reply != "What did you do?" for turn in service.repo.chat_turns(opened["sessionId"])
    )


def test_a_dead_provider_falls_back_to_a_fixed_line(db_session):
    service = build(db_session, llm=BrokenLLM())
    opened = service.open("roleplay", "daily.greeting")

    got = service.nudge(opened["sessionId"])

    assert got["text"] == "Take your time. What do you think?"


def test_the_second_nudge_never_repeats_the_first(db_session):
    llm = ScriptedLLM(
        [
            "Hi! I am Sam, your new neighbour. What did you do today?",
            "What did you do?",
            "What did you do?",
        ]
    )
    service = build(db_session, llm=llm)
    opened = service.open("roleplay", "daily.greeting")

    first = service.nudge(opened["sessionId"])["text"]
    second = service.nudge(opened["sessionId"])["text"]

    # The prompt is told what was asked; the server still refuses to voice the same line twice.
    assert "Do not repeat: What did you do?" in llm.users[-1]
    assert second != first


def test_a_broken_provider_alternates_its_fallback(db_session):
    service = build(db_session, llm=BrokenLLM())
    opened = service.open("roleplay", "daily.greeting")

    first = service.nudge(opened["sessionId"])["text"]
    second = service.nudge(opened["sessionId"])["text"]

    assert first != second
