"""Weakness keys.

A (kind, key) pair has to name a weakness the same learner would hit again, so the key is built
from the reference side of the material: the word that was supposed to be said, and where in that
word the sound sits. The recognized phone is left out on purpose. Sentence-mode SOE returns no
reference phone and reports only what it heard, while word mode echoes the reference back, so a
key containing the phone symbol would split one mispronunciation into several keys and the count
would never accumulate.
"""

import re
from dataclasses import dataclass
from typing import Literal

WeaknessKind = Literal["phoneme", "missing_chunk", "grammar_pattern", "fluency"]


@dataclass(frozen=True)
class WeaknessHint:
    kind: str
    key: str
    count: int


# A word scoring under this was not pronounced wrong so much as not said at all, which is a
# vocabulary problem and belongs in the chunk library rather than in a phoneme count.
MIN_WORD_SCORE = 60.0
MIN_PHONE_SCORE = 30.0

# Keys are compared as plain strings, so their shape has to be canonical.
_NOT_KEY_CHARS = re.compile(r"[^a-z0-9\s]")
_WHITESPACE = re.compile(r"\s+")


def normalize_text(text: str) -> str:
    """Lowercase, punctuation-free, single-spaced: the form a key is allowed to take."""
    return _WHITESPACE.sub(" ", _NOT_KEY_CHARS.sub("", text.lower())).strip()


def phoneme_key(word: str, index: int) -> str:
    """`word#position`, e.g. `think#0`."""
    return f"{normalize_text(word)}#{index}"


def pick_phoneme(
    words: list[tuple[str, float, list[float]]],
) -> tuple[str, int] | None:
    """The weakest phone of a word the learner otherwise said, as `(word, position)`.

    Words are given as `(word, word_score, phone_scores)`. Only words above MIN_WORD_SCORE are
    considered, and only tokens that survive normalize_text: SOE reports punctuation as `*` with
    a negative score, which would otherwise key an empty word.
    """
    best: tuple[str, int, float] | None = None
    for word, word_score, phone_scores in words:
        if word_score < MIN_WORD_SCORE or not normalize_text(word):
            continue
        for index, score in enumerate(phone_scores):
            if score < MIN_PHONE_SCORE and (best is None or score < best[2]):
                best = (word, index, score)
    return (best[0], best[1]) if best else None
