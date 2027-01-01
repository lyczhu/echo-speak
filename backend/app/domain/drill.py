import re
from datetime import datetime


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


def retell_ok(transcript: str, reference: str, *, min_coverage: float = 0.6) -> bool:
    """Content-word coverage of the reference in the transcript, ignoring function words and
    inflection. The default 0.6 judges a gist retell where paraphrase is allowed; verbatim
    contexts (review, read-aloud, retake) pass min_coverage=1.0 so a meaning-changing word fails.
    """
    wanted = content_words(reference)
    if not wanted:
        return False
    return len(wanted & content_words(transcript)) / len(wanted) >= min_coverage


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


def scene_reason(evidence: dict, now: datetime) -> str:
    """Why this scene is next, in one line the home preview and the drawer both show."""
    if evidence["due"]:
        return "有到期语块，先巩固"
    if evidence["weakness"]:
        return f"上次 {evidence['weakness']} 处薄弱，先补"
    last = evidence["lastPracticedAt"]
    if last is None:
        return "还没练过"
    days = (now - last).days
    return f"{days} 天没练过" if days >= 1 else "今天练过，轮到其他场景"
