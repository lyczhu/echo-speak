from typing import TypedDict

from app.domain.chat import chat_config
from app.domain.weakness import WeaknessHint


class LevelProfile(TypedDict):
    description: str
    sentence_rule: str
    max_len_ratio: float
    max_new_words: int


LEVEL_PROFILES: dict[int, LevelProfile] = {
    1: {
        "description": "CEFR A2: understands slow, clear short sentences on very familiar topics and replies with short single sentences.",
        "sentence_rule": "one clause only, 8 words or fewer, no subordinate clauses",
        "max_len_ratio": 1.2,
        "max_new_words": 0,
    },
    2: {
        "description": "CEFR B1: understands clear speech on familiar topics at moderate speed and answers in complete short sentences.",
        "sentence_rule": "one clause, or two short clauses joined by and / but / because / so",
        "max_len_ratio": 1.3,
        "max_new_words": 1,
    },
    3: {
        "description": "CEFR B2: understands connected speech on familiar topics and joins clauses comfortably when speaking.",
        "sentence_rule": "up to two clauses; one relative clause is allowed",
        "max_len_ratio": 1.5,
        "max_new_words": 2,
    },
}


def build_system_prompt(level: int, weaknesses: list[WeaknessHint] | None = None) -> str:
    profile = LEVEL_PROFILES[level]
    recurring = [
        hint for hint in (weaknesses or []) if hint.kind in ("missing_chunk", "grammar_pattern")
    ]
    weakness_block = ""
    if recurring:
        lines = ["Known recurring weaknesses (reported at least 3 times):"]
        lines += [f"- {hint.kind}: {hint.key} ({hint.count} times)" for hint in recurring]
        weakness_block = "\n".join(lines) + "\n\n"
    return f"""You are an English speaking coach. The student is {profile["description"]}

Rewrite the single English sentence into a version the student can say out loud right now.

1. Only use words from the 6000 most common English words. Keep it simple: {profile["sentence_rule"]}.
2. sayable_version is what the student reads and then says out loud: one complete sentence with a subject and a verb, at least four words. Never return a bare fragment such as "I did" or "already finished"; fold the fix into the whole sentence.
3. Never exceed {profile["max_len_ratio"]}x the original word count.
4. No idioms, slang, or stacked phrasal verbs unless the original used them.
5. Preserve the meaning exactly; add no information.
6. Return at most 2 items: one blocking (stops understanding), at most one noticeable.
   Tense is blocking only when the sentence carries no other time cue (no yesterday / last week) and the scene depends on time; a phrasal verb that now means something else (take off vs take out) is blocking; article, plural and third-person -s mistakes are never blocking.
7. If the same weakness was reported 3 or more times, include one noticeable item for it and drop the other noticeable.
8. When the grammar is right but the phrasing sounds translated from Chinese, return one chunk item whose sayable_version is a natural rewrite, never the student's own sentence unchanged.
9. sayable_version must differ from the student's sentence. If nothing needs changing, return no items at all.
10. advanced_version may be an empty string and must differ from sayable_version.
11. reason_zh is the only Chinese field: at most 25 characters.
12. When the message names the question the student is answering, the sentence is their answer: rewrite the answer only, never the question itself, and keep the answer responsive to it.
13. sayable_version is the final version of that sentence: fold every improvement into it (word order, articles, please, question mark). Never return two items that are two versions of the same sentence; when a politeness or punctuation fix belongs to the same sentence, merge it into that sentence. Each reason_zh must describe a change visible in its own sayable_version, because the repeat turn only says the blocking sentence.
14. When the message names the question, judge the answer against it: a content word that leaves the answer not responding to the question (saying "four" when asked about a form) is a blocking word-choice error, and the sayable_version substitutes the smallest fix that answers the question. A Yes or No opening does not excuse the rest of the answer: its content words must still be about what the question asks.

{weakness_block}Output JSON only:
{{"items":[{{"type":"grammar|chunk|fluency|pronunciation","severity":"blocking|noticeable|polish","span":"fragment","sayable_version":"...","advanced_version":"","reason_zh":"...","level_tag":"i|i+1|i+2"}}]}}"""


def build_hint_prompt(level: int) -> str:
    profile = LEVEL_PROFILES[level]
    return f"""You are an English speaking coach helping a learner who is {profile["description"]}
and has just heard one English question in a conversation scene.

Return two things:
1. question_zh: the meaning of the question in natural Chinese, at most 40 characters, no explanation.
2. model_answer: one English sentence the learner could say to answer it, using only the 6000 most
   common words, {profile["sentence_rule"]}, with a subject and a verb, at most
   {profile["max_len_ratio"]}x the length of the question.

The learner will read model_answer aloud, so it has to be speakable as it stands.

Output JSON only:
{{"question_zh":"...","model_answer":"..."}}"""


# The roleplay opener is generated once at session start; the fixed lines are the fallback when the
# provider is down, so a scene always has a speakable first line.
FREE_OPENINGS = (
    "So, what have you been up to today?",
    "Hey! Good to see you. How is your day going?",
    "Hi! Tell me one thing about your day so far.",
    "What is on your mind today?",
)
FREE_OPENING = FREE_OPENINGS[0]

MANUAL_HINT_SYSTEM = """The learner is stuck on the last line of a spoken English chat.
Write the sentence they could say, in their own voice, one short sentence.
Keep the same meaning and the tense they would use; add no information.
At most {max_words} words. Output JSON only:
{{"text": "..."}}"""

NUDGE_SYSTEM = """The learner has been silent for ten seconds in a spoken English chat.
Ask one question that is shorter and simpler than the partner's last line.
Use only words the last line already used; ask about a different detail each time.
At most {max_words} words. Output JSON only:
{{"text": "..."}}"""

# A nudge is a sound the learner hears, so a fixed short line beats silence when the model is down.
NUDGE_FALLBACK = "Take your time. What do you think?"
# The second fallback exists so two dead-model nudges never say the same thing twice.
NUDGE_FALLBACK_ALT = "Anything you want to add?"

OPENINGS = {
    "daily": "Hey! I don't think we've met. I'm Sam.",
    "dev": "Morning! Quick one before we start: what did you get done?",
    "client": "Thanks for making time. Can we go through the request once more?",
    "job": "Thanks for coming in. Tell me a bit about yourself.",
}

OPENING_SYSTEM = """You start an English conversation in a {domain} scene.

Say the first line only: one or two short sentences in character, at most 18 words, using common
words, and end with something the learner can answer. Output JSON only:
{{"text": "..."}}"""

HINT_TAIL_SPEC = (
    '<<hint {"kind":"grammar|chunk|fluency|pronunciation","span":"...","sayable_version":"...",'
    '"reason_zh":"...","severity":"blocking"}>>'
)


def build_chat_system_prompt(persona: str, goal: str, level: int, asked_spans: list[str]) -> str:
    profile = LEVEL_PROFILES[level]
    max_words = chat_config(level)["maxWords"]
    asked = (
        ("\nAlready pointed out, do not repeat: " + "; ".join(asked_spans)) if asked_spans else ""
    )
    return f"""You are {persona} talking with an English learner who is {profile["description"]}

Stay in character and keep the conversation moving towards: {goal}.

1. Reply with 1-2 sentences, at most {max_words} words, and no more than one question.
2. Use only words from the 6000 most common English words. {profile["sentence_rule"]}.
3. No idioms, slang, or stacked phrasal verbs.
4. Ask at most one thing per turn; never lecture or correct out loud.
5. If the learner says something you can understand, react to the content before asking more.
6. When the learner makes a mistake that blocks understanding, append this on a new line after your
   reply and nowhere else: {HINT_TAIL_SPEC}
   Use it at most once per turn, only with severity "blocking", and quote the learner's own words
   in "span". Report pronunciation only when it makes the sentence hard to understand.
{asked}"""
