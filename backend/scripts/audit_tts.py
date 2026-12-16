"""Audibility audit for seeded prompt templates.

Edge-TTS compresses unstressed words, and a pronoun clitic squeezed to about 120 ms stops being
recognisable once the learner has to retell the line. The audit synthesises each template at the
rate its level uses, aligns the ASR word timings back onto the template tokens, and reports every
clitic under SHORT_CLITIC_MS. Other function words are read short by design, so they are only
recorded. Run from backend/: uv run python -m scripts.audit_tts
"""

import asyncio
import base64
import json
import re
from difflib import SequenceMatcher
from pathlib import Path

import edge_tts
import httpx

from app.adapters.tts import rate_to_percent
from app.db.seed import SCENARIOS
from app.domain.drill import SPEED_BY_LEVEL
from app.settings import settings

REPORT = Path("out/tts_audit.json")

# A clitic below this length is a mumbled beat in the middle of a phrase, not a word.
SHORT_CLITIC_MS = 150

CLITIC = re.compile(r"^(?P<base>[a-z]+)(?:'(?P<suffix>s|re|ve|ll|d|m)|(?P<neg>n't))$")
HAS_CLITIC = re.compile(r"\w'\w")


def word_parts(word: str) -> list[str]:
    """Split a token the way the ASR hands it back: "we're" arrives as "we re"."""
    cleaned = re.sub(r"[^A-Za-z']", "", word).replace("\u2019", "'").lower()
    match = CLITIC.match(cleaned)
    if match:
        return [match["base"], "t" if match["neg"] else match["suffix"]]
    return [cleaned] if cleaned else []


def parts_of(text: str) -> tuple[list[str], list[int]]:
    """All parts of a text plus, for each part, the index of the word it came from."""
    parts: list[str] = []
    owner: list[int] = []
    for index, word in enumerate(text.split()):
        for part in word_parts(word):
            parts.append(part)
            owner.append(index)
    return parts, owner


def align(template: list[str], heard: list[str]) -> dict[int, int]:
    """Map template part positions onto heard positions; replaced parts pair up in order."""
    mapping: dict[int, int] = {}
    matcher = SequenceMatcher(None, template, heard, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for offset in range(i2 - i1):
                mapping[i1 + offset] = j1 + offset
        elif tag == "replace":
            for offset in range(min(i2 - i1, j2 - j1)):
                mapping[i1 + offset] = j1 + offset
    return mapping


def transcribe_words(audio: bytes) -> list[dict]:
    """Word timings from the ASR endpoint; only this audit needs the boundaries."""
    payload = {
        "model": settings.asr_model,
        "input": {
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "input_audio",
                            "input_audio": {
                                "data": "data:audio/mp3;base64," + base64.b64encode(audio).decode()
                            },
                        }
                    ],
                }
            ]
        },
        "parameters": {"format": "mp3"},
    }
    resp = httpx.post(
        f"{settings.asr_base_url}{settings.asr_path}",
        headers={"Authorization": f"Bearer {settings.require('asr_api_key')}"},
        json=payload,
        timeout=60,
    )
    resp.raise_for_status()
    sentence = (resp.json() or {}).get("sentence") or {}
    return sentence.get("words") or []


async def synth(text: str, rate: float) -> bytes:
    voice = edge_tts.Communicate(text, settings.tts_voice, rate=rate_to_percent(rate))
    return b"".join([chunk["data"] async for chunk in voice.stream() if chunk["type"] == "audio"])


def measure(text: str, rate: float) -> tuple[list[dict], str]:
    """Spoken length of every template word plus the transcript the timings came from."""
    audio = asyncio.run(synth(text, rate))
    heard = transcribe_words(audio)
    transcript = " ".join(word.get("text", "").strip() for word in heard)
    template_parts, template_owner = parts_of(text)
    heard_parts, heard_owner = parts_of(" ".join(word.get("text", "") for word in heard))
    mapping = align(template_parts, heard_parts)

    spans: dict[int, list[int]] = {}
    for part_index, word_index in enumerate(template_owner):
        heard_index = mapping.get(part_index)
        if heard_index is None:
            continue
        word = heard[heard_owner[heard_index]]
        span = spans.setdefault(word_index, [word["begin_time"], word["end_time"]])
        span[0] = min(span[0], word["begin_time"])
        span[1] = max(span[1], word["end_time"])

    words = text.split()
    return [
        {"word": words[index], "ms": end - begin, "begin": begin, "end": end}
        for index, (begin, end) in sorted(spans.items())
    ], transcript


def templates() -> list[dict]:
    rows = []
    for scenario in SCENARIOS:
        for prompt in scenario["prompts"]:
            if not HAS_CLITIC.search(prompt["template"]):
                continue
            values = {name: options[0] for name, options in prompt.get("slots", {}).items()}
            rows.append(
                {
                    "slug": scenario["slug"],
                    "level": prompt["level"],
                    "template": prompt["template"],
                    "text": prompt["template"].format(**values),
                }
            )
    return rows


def main() -> int:
    rows = []
    for item in templates():
        rate = SPEED_BY_LEVEL[item["level"]]
        try:
            words, transcript = measure(item["text"], rate)
        except Exception as exc:  # noqa: BLE001
            rows.append({**item, "rate": rate, "error": str(exc)[:200]})
            print(f"ERROR {item['slug']} L{item['level']} | {exc}", flush=True)
            continue
        clitics = [word for word in words if len(word_parts(word["word"])) > 1]
        short = sorted(
            (word for word in clitics if word["ms"] < SHORT_CLITIC_MS), key=lambda w: w["ms"]
        )
        rows.append(
            {
                **item,
                "rate": rate,
                "transcript": transcript,
                "clitics": clitics,
                "words": words,
                "short": short,
            }
        )
        flag = " ".join(f"{word['word']}={word['ms']}ms" for word in short) or "ok"
        print(f"{item['slug']:28s} L{item['level']} {flag}", flush=True)

    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")

    flagged = [row for row in rows if row.get("short")]
    errors = [row for row in rows if row.get("error")]
    print()
    print(f"audited {len(rows)} templates, {len(flagged)} with a clitic under {SHORT_CLITIC_MS} ms")
    print(f"errors: {len(errors)}")
    for row in flagged:
        words = " ".join(f"{word['word']}={word['ms']}ms" for word in row["short"])
        print(f"  {row['slug']:28s} L{row['level']} {words}")
        print(f"    heard as: {row['transcript']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
