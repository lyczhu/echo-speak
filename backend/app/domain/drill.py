import re


def pick_prompt(prompts: list[dict], *, level: int, session_index: int) -> tuple[str, str]:
    """Templates are grouped by level; `session_index` walks the group in order and shifts the slot
    values, so a scenario covers every template before any sentence repeats."""
    match = [item for item in prompts if item.get("level") == level] or [
        item for item in prompts if item.get("level") == 1
    ]
    if not match:
        raise ValueError("scenario has no prompt templates")
    template = match[session_index % len(match)]
    values = {
        name: options[(session_index // len(match) + offset) % len(options)]
        for offset, (name, options) in enumerate(template.get("slots", {}).items())
    }
    return template["template"].format(**values), template.get("hintZh", "")


SPEED_BY_LEVEL = {1: 0.75, 2: 0.9, 3: 1.0}

STOPWORDS = {
    "a",
    "about",
    "also",
    "am",
    "an",
    "and",
    "any",
    "anything",
    "are",
    "as",
    "at",
    "be",
    "been",
    "but",
    "by",
    "can",
    "could",
    "did",
    "do",
    "does",
    "for",
    "from",
    "had",
    "has",
    "have",
    "he",
    "her",
    "here",
    "him",
    "how",
    "i",
    "if",
    "in",
    "is",
    "it",
    "its",
    "just",
    "me",
    "my",
    "no",
    "not",
    "of",
    "on",
    "or",
    "out",
    "she",
    "so",
    "some",
    "something",
    "than",
    "that",
    "the",
    "them",
    "then",
    "there",
    "these",
    "they",
    "this",
    "those",
    "to",
    "too",
    "up",
    "very",
    "was",
    "we",
    "were",
    "what",
    "when",
    "where",
    "why",
    "will",
    "with",
    "would",
    "you",
    "your",
}


def _stem(word: str) -> str:
    for suffix in ("ing", "ed", "es", "s"):
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def retell_ok(transcript: str, reference: str) -> bool:
    """Retelling counts as understood when 60% of the reference content words appear in the
    transcript. Function words and inflection are ignored, so paraphrasing is allowed: a question
    like "What did you work on yesterday?" is judged on work / yesterday, not on "did"."""

    def words(text: str) -> set[str]:
        return {
            _stem(word) for word in re.findall(r"[a-z']+", text.lower()) if word not in STOPWORDS
        }

    wanted = words(reference)
    if not wanted:
        return False
    return len(wanted & words(transcript)) / len(wanted) >= 0.6


def plan_task(turn_count: int, listen_prompt: str, answer_prompt: str | None = None) -> dict:
    """One session walks listen -> answer -> feedback -> repeat -> settle. When a chunk is due, the
    listening turn replays that chunk while the answer turn still uses the scene's question."""
    if turn_count == 0:
        return {
            "kind": "listen_retell",
            "promptText": listen_prompt,
            "hintZh": "先听，然后用一句话复述",
        }
    if turn_count == 1:
        return {
            "kind": "speak_answer",
            "promptText": answer_prompt or listen_prompt,
            "hintZh": "用你自己的话说",
        }
    raise ValueError("repeat prompt must come from the chosen feedback item")
