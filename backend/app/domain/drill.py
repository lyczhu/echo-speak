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


def content_words(text: str) -> set[str]:
    return {_stem(word) for word in re.findall(r"[a-z']+", text.lower()) if word not in STOPWORDS}


# The repeat turn asks the learner to say the text back, and retell_ok compares content words;
# anything shorter is a fragment the learner cannot work with.
MIN_TARGET_WORDS = 4
MIN_TARGET_CONTENT_WORDS = 2


def can_be_repeat_target(text: str) -> bool:
    """Whether this text can be what the repeat turn asks the learner to say.

    A fragment such as "I did" or "already finished" names the fix without giving a sentence to
    say, and retell_ok cannot judge it either because the stopword filter empties the reference
    set.
    """
    if len(re.findall(r"[A-Za-z']+", text)) < MIN_TARGET_WORDS:
        return False
    return len(content_words(text)) >= MIN_TARGET_CONTENT_WORDS


def retell_ok(transcript: str, reference: str) -> bool:
    """Retelling counts as understood when 60% of the reference content words appear in the
    transcript. Function words and inflection are ignored, so paraphrasing is allowed: a question
    like "What did you work on yesterday?" is judged on work / yesterday, not on "did"."""
    wanted = content_words(reference)
    if not wanted:
        return False
    return len(wanted & content_words(transcript)) / len(wanted) >= 0.6


# An answer that reuses this much of the question without adding content is the learner reading
# the question back, not answering it.
ECHO_OVERLAP = 0.8
ECHO_MAX_NEW_WORDS = 1


def echoes_prompt(transcript: str, prompt: str) -> bool:
    """Whether the transcript is the question read back instead of an answer to it.

    Only the answer turn shows the question, so this is the one place where reading it aloud is
    possible; a retell is judged by retell_ok because there the text was never visible. Words the
    question never had are what an answer is made of, so their absence is the real signal.
    """
    wanted = content_words(prompt)
    if not wanted:
        return False
    got = content_words(transcript)
    return (
        len(wanted & got) / len(wanted) >= ECHO_OVERLAP and len(got - wanted) <= ECHO_MAX_NEW_WORDS
    )


def plan_task(turn_count: int, listen_prompt: str, answer_prompt: str | None = None) -> dict:
    """One session walks listen -> answer -> feedback -> repeat -> settle. When a chunk is due, the
    listening turn replays that chunk while the answer turn still uses the scene's question."""
    if turn_count == 0:
        return {
            "kind": "listen_retell",
            "promptText": listen_prompt,
            "hintZh": "先听，然后说说你听到什么",
        }
    if turn_count == 1:
        return {
            "kind": "speak_answer",
            "promptText": answer_prompt or listen_prompt,
            "hintZh": "用你自己的话说",
        }
    raise ValueError("repeat prompt must come from the chosen feedback item")
