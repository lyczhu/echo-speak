from types import SimpleNamespace

from app.adapters.tts import OnlineTTS
from app.db.seed import SCENARIOS
from app.domain.drill import SPEED_BY_LEVEL, pick_prompt
from app.settings import settings
from scripts.warm_tts import task_sentences


def test_task_sentences_cover_every_pick_prompt_output():
    scenarios = [SimpleNamespace(prompts=row["prompts"]) for row in SCENARIOS]
    pairs = set(task_sentences(scenarios))
    for row in SCENARIOS:
        for level in (1, 2, 3):
            for index in range(40):
                text, _ = pick_prompt(row["prompts"], level=level, session_index=index)
                assert (text, SPEED_BY_LEVEL[level]) in pairs


def test_task_sentences_dedupe_and_use_the_level_speed():
    scenario = SimpleNamespace(
        prompts=[
            {"level": 1, "template": "Hi, are you {who}?", "slots": {"who": ["a", "b"]}},
            {"level": 1, "template": "Hi, are you {who}?", "slots": {"who": ["a", "b"]}},
        ]
    )
    assert task_sentences([scenario]) == [("Hi, are you a?", 0.75), ("Hi, are you b?", 0.75)]


def test_cache_path_is_keyed_by_text_and_rate(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    tts = OnlineTTS()
    path = tts.cache_path("Hello.", 0.9)
    assert path.parent == tmp_path / "tts"
    assert path.suffix == ".mp3"
    assert path != tts.cache_path("Hello.", 1.0)
    assert path != tts.cache_path("Other.", 0.9)
