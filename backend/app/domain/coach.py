from typing import Literal

from pydantic import BaseModel, Field

from app.adapters.types import LLMProvider
from app.domain.drill import can_be_repeat_target
from app.domain.prompts import LEVEL_PROFILES, LevelProfile, build_hint_prompt, build_system_prompt
from app.domain.vocab import introduced_rare, length_ratio, tokens
from app.domain.weakness import WeaknessHint, normalize_text

COACH_PROMPT_VERSION = "coach-v6"
HINT_PROMPT_VERSION = "hint-v1"


class FeedbackDraft(BaseModel):
    type: Literal["grammar", "chunk", "fluency", "pronunciation"]
    severity: Literal["blocking", "noticeable", "polish"]
    span: str = ""
    sayable_version: str = Field(min_length=1)
    advanced_version: str = ""
    reason_zh: str = Field(min_length=1, max_length=40)
    level_tag: Literal["i", "i+1", "i+2"]


class FeedbackList(BaseModel):
    items: list[FeedbackDraft] = Field(default_factory=list, max_length=2)


class Hint(BaseModel):
    question_zh: str = Field(min_length=1, max_length=200)
    model_answer: str = Field(min_length=1, max_length=300)


def answer_hint(question: str, level: int, llm: LLMProvider) -> Hint:
    return llm.json(build_hint_prompt(level), question, Hint)


def enforce_level(original: str, item: FeedbackDraft, profile: LevelProfile) -> list[str]:
    problems: list[str] = []
    ratio = length_ratio(original, item.sayable_version)
    added = len(tokens(item.sayable_version)) - len(tokens(original))
    # On a short original the ratio is punitive (4 words + 1 already 1.25x), so a minimal fix
    # gets a small absolute budget; longer rewrites still have to meet the ratio cap.
    if ratio > profile["max_len_ratio"] and added > 2:
        problems.append(f"length {ratio}x > {profile['max_len_ratio']}x")
    rare = introduced_rare(original, item.sayable_version)
    if len(rare) > profile["max_new_words"]:
        problems.append("new words " + ",".join(sorted(rare)))
    return problems


def analyze_turn(
    transcript: str,
    level: int,
    llm: LLMProvider,
    intent: str = "",
    weaknesses: list[WeaknessHint] | None = None,
) -> list[FeedbackDraft]:
    user = f"Student sentence: {transcript}"
    if intent:
        user += f"\nThe student is answering: {intent}"
    parsed = llm.json(build_system_prompt(level, weaknesses), user, FeedbackList)
    profile = LEVEL_PROFILES[level]
    for item in parsed.items:
        # A blocking item without a span cannot drive the repeat turn, so it is demoted.
        if item.severity == "blocking" and not item.span:
            item.severity = "noticeable"
    kept = [item for item in parsed.items if not enforce_level(transcript, item, profile)]
    kept = kept[:2]

    recurring = next(
        (hint for hint in (weaknesses or []) if hint.kind == "missing_chunk" and hint.count >= 3),
        None,
    )
    if (
        recurring
        and can_be_repeat_target(recurring.key)
        and normalize_text(transcript) != recurring.key
        and not any(item.type == "chunk" and item.severity == "blocking" for item in kept)
    ):
        blocking = [item for item in kept if item.severity == "blocking"][:1]
        readable = recurring.key[:1].upper() + recurring.key[1:]
        injected = FeedbackDraft(
            type="chunk",
            severity="noticeable",
            span=recurring.key,
            sayable_version=readable,
            reason_zh=f"这个说法已经错过 {recurring.count} 次",
            level_tag="i",
        )
        kept = (blocking + [injected])[:2]
    return kept
