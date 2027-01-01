import json
import re
from typing import Any

from app.domain.drill import can_be_repeat_target, content_words
from app.domain.vocab import length_ratio, tokens

CHAT_PROMPT_VERSION = "chat-v1"

# Match the whole marker; the JSON payload is then read out of it, so an unreadable tail is still
# stripped from what the learner hears.
HINT_TAIL_RE = re.compile(r"<<hint\b(.*?)>>", re.DOTALL)
# A marker that never closes must not be voiced either: this is where an unfinished one starts.
TAIL_OPEN = "<<hint"
SENTENCE_END = ".!?"
MAX_HINT_REASON = 40
MIN_REPLY_WORDS = 4

# vadStopMs follows the band: a learner who needs longer to finish a sentence must not be cut off.
CONFIG_BY_LEVEL: dict[int, dict[str, Any]] = {
    1: {"vadStopMs": 1200, "rate": 0.75, "maxWords": 10},
    2: {"vadStopMs": 900, "rate": 0.9, "maxWords": 16},
    3: {"vadStopMs": 700, "rate": 1.0, "maxWords": 20},
}

LIMITS = {"roleplay": (180, 240), "free": (300, 300)}

# Free chat gains three minutes because its soft limit is also the stop, so a one-minute extension
# would read as no extension at all.
EXTENSIONS = {"roleplay": (120, 120), "free": (180, 180)}

_CLOSING_COUNT = {1: "one", 2: "two", 3: "three"}
_LETTER_RE = re.compile(r"[A-Za-z]")


def chat_config(level: int) -> dict[str, Any]:
    return dict(CONFIG_BY_LEVEL[level])


def limits_for(mode: str) -> tuple[int, int]:
    return LIMITS[mode]


def extended_limits(mode: str, soft: int, hard: int) -> tuple[int, int]:
    add_soft, add_hard = EXTENSIONS[mode]
    return soft + add_soft, hard + add_hard


class ReplyStream:
    """Turns LLM deltas into speakable sentences plus the stripped hint tail.

    The whole buffer is scanned for the tail marker: a marker split across pieces still lands in
    `hint` instead of being voiced, and a marker that never closes is dropped at the end of the
    stream, because raw JSON is not something the learner should hear. A candidate that
    holds no letters (a stray "!" left by an abbreviation split) is dropped rather than voiced.
    """

    def __init__(self) -> None:
        self._buffer = ""
        self._body: list[str] = []
        self._hint: dict | None = None

    def feed(self, piece: str) -> list[str]:
        self._buffer += piece
        matched = HINT_TAIL_RE.search(self._buffer)
        if matched:
            self._hint = _decode_hint(matched.group(1)) or self._hint
            self._buffer = self._buffer[: matched.start()] + self._buffer[matched.end() :]
        out: list[str] = []
        while True:
            cut = _next_sentence_end(self._buffer)
            if cut is None:
                break
            sentence, self._buffer = self._buffer[:cut].strip(), self._buffer[cut:].lstrip()
            if _LETTER_RE.search(sentence):
                out.append(sentence)
        self._body.extend(out)
        return out

    def finish(self) -> tuple[str, dict | None]:
        tail = self._buffer.strip()
        self._buffer = ""
        # The stream ended without closing the marker: keep the speech, drop the raw tail.
        started = tail.find(TAIL_OPEN)
        if started != -1:
            tail = tail[:started].strip()
        if tail and _LETTER_RE.search(tail):
            self._body.append(tail)
        return tail, self._hint

    def body(self) -> str:
        """Every spoken piece seen so far, in order: this is what the turn stores, so a replay
        re-emits the same sentences without calling the providers again."""
        return " ".join(self._body)


def _next_sentence_end(buffer: str) -> int | None:
    for index, char in enumerate(buffer):
        if char not in SENTENCE_END:
            continue
        if char == "." and index and buffer[index - 1].isdigit():
            following = buffer[index + 1 : index + 2]
            if not following:
                return None  # "3." may still become "3.5", so the piece is not a sentence yet
            if following.isdigit():
                continue
        end = index + 1
        while end < len(buffer) and buffer[end] in {'"', "'", ")", *SENTENCE_END}:
            end += 1
        return end
    return None


def _decode_hint(inner: str) -> dict | None:
    start, end = inner.find("{"), inner.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        parsed = json.loads(inner[start : end + 1])
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


def parse_hint_tail(text: str) -> tuple[str, dict | None]:
    matched = HINT_TAIL_RE.search(text)
    if not matched:
        return text.strip(), None
    body = (text[: matched.start()] + text[matched.end() :]).strip()
    return body, _decode_hint(matched.group(1))


def accept_hint(
    hint: dict | None,
    transcript: str,
    seen_spans: set[str],
    *,
    max_len_ratio: float,
) -> dict | None:
    """Every rule in one place: anything broken is dropped so a correction never wins over the
    conversation. `span` is matched case-insensitively because the model capitalises whatever it
    quotes and ASR keeps the learner's own casing. `max_len_ratio` is the caller's band cap, so a
    Lv1 learner is not handed a Lv3-length sentence to repeat."""
    if not isinstance(hint, dict):
        return None
    if hint.get("severity") != "blocking":
        return None
    span = str(hint.get("span") or "").strip()
    sayable = str(hint.get("sayable_version") or "").strip()
    reason = str(hint.get("reason_zh") or "").strip()
    if not span or span.lower() not in (transcript or "").lower():
        return None
    if not sayable or sayable == transcript or not can_be_repeat_target(sayable):
        return None
    ratio = length_ratio(transcript, sayable)
    added = len(tokens(sayable)) - len(tokens(transcript))
    # Same grace the coach gives a minimal fix: on a short sentence the ratio alone is punitive.
    if (ratio > max_len_ratio and added > 2) or len(tokens(sayable)) < MIN_REPLY_WORDS:
        return None
    if not reason or len(reason) > MAX_HINT_REASON:
        return None
    if span.lower() in {item.lower() for item in seen_spans}:
        return None
    kind = str(hint.get("kind") or "grammar")
    return {
        "kind": kind,
        "span": span,
        "sayable": sayable,
        "reasonZh": reason,
    }


def goal_progress(points: list[dict], transcripts: list[str]) -> list[bool]:
    """A goal is reached when one of its key words comes back from anything the learner said. A
    point is a seed-written hint, not a sentence, so requiring most of its words would judge a
    correct answer wrong just because it was phrased differently."""
    said: set[str] = set()
    for text in transcripts:
        said |= content_words(text)
    out: list[bool] = []
    for point in points or []:
        wanted = content_words(str(point.get("en") or ""))
        out.append(bool(wanted & said))
    return out


def digest(turns: list[tuple[str, str]], limit: int = 400) -> str:
    """Older rounds arrive as one prefixed summary: a second model call to compress them would
    sit on the critical path of the reply the learner is waiting for."""
    joined = " / ".join(f"{'U' if role == 'user' else 'A'}: {text}" for role, text in turns if text)
    return joined[:limit]


def closing_line(reached: int, total: int) -> str:
    if total == 0:
        return "Nice talking to you. See you around!"
    word = _CLOSING_COUNT.get(reached, str(reached))
    total_word = _CLOSING_COUNT.get(total, str(total))
    return f"So, {word} of {total_word} things covered. Nice talking to you!"


def _rank(item: dict, recurring_keys: set[str]) -> int:
    if item.get("severity") == "blocking":
        return 0
    if str(item.get("sayable_version") or "").strip().lower() in recurring_keys:
        return 1
    return 2


def pick_review_items(turns: list[dict], recurring: list[dict], limit: int = 3) -> list[dict]:
    """Wrong sentences worth saying again: blocking first, then a weakness reported 3+ times,
    then noticeable items. Polish never enters; the same span appears once; a fragment that
    cannot be said aloud is skipped."""
    recurring_keys = {
        str(row.get("key") or "").strip().lower()
        for row in recurring or []
        if int(row.get("count") or 0) >= 3
    }
    seen: set[str] = set()
    picked: list[tuple[int, int, dict]] = []
    for turn in turns:
        turn_idx = int(turn.get("idx") or 0)
        for item in turn.get("errors") or []:
            if item.get("severity") not in ("blocking", "noticeable"):
                continue
            sayable = str(item.get("sayable_version") or "").strip()
            span = str(item.get("span") or "").strip() or sayable
            if not can_be_repeat_target(sayable) or span.lower() in seen:
                continue
            seen.add(span.lower())
            picked.append(
                (
                    _rank(item, recurring_keys),
                    turn_idx,
                    {
                        "span": span,
                        "sayable": sayable,
                        "advanced": str(item.get("advanced_version") or "").strip(),
                        "reasonZh": str(item.get("reason_zh") or ""),
                        "severity": str(item.get("severity")),
                        "turnIdx": turn_idx,
                        "done": False,
                    },
                )
            )
    return [row for _, _, row in sorted(picked, key=lambda entry: (entry[0], entry[1]))[:limit]]


def turn_timeline(turns: list[dict], points: list[dict]) -> list[dict]:
    """One marker per learner turn: whether it carried a blocking error and whether it moved a goal
    point. The report navigates by these two facts and nothing else."""
    out: list[dict] = []
    for turn in turns:
        transcript = str(turn.get("transcript") or "")
        out.append(
            {
                "idx": int(turn.get("idx") or 0),
                "blocking": any(
                    item.get("severity") == "blocking" for item in turn.get("errors") or []
                ),
                "goal": any(goal_progress(points, [transcript])),
            }
        )
    return out


def session_stats(session: dict, turns: list[dict], *, blocking: int) -> dict:
    """How much the learner actually said: minutes, rounds and words per round. A score would
    imply a reference sentence, and free speech has none."""
    spoken = [turn for turn in turns if turn.get("role") == "user" and turn.get("transcript")]
    words = sum(len(tokens(str(turn["transcript"]))) for turn in spoken)
    rounds = int(session.get("turn_count") or 0) or len(spoken)
    return {
        "turns": rounds,
        "spokenSec": round(int(session.get("spoken_ms") or 0) / 1000),
        "wordsPerTurn": round(words / rounds, 1) if rounds else 0.0,
        "blocking": blocking,
    }
