"""V5a text-level feedback quality: 10 error sentences + 10 correct ones through the coach.

No audio and no database writes: the text goes straight to analyze_turn, so ASR noise and the
practice library stay out of the measurement. Run from backend/:
uv run python -m scripts.v5a_text_feedback
"""

import json
from pathlib import Path

from app.adapters.llm import ChatLLM
from app.domain.coach import analyze_turn

QUESTION = "What did you do yesterday?"
LEVEL = 2
# Level 2 caps sayable sentences at 14 words; i+2 tags are above the learner's band.
WORD_CAP = 14
REPORT = Path("out/v5a.json")

CASES = [
    ("a01", "Yesterday I work on the login page."),
    ("a02", "I fix the bug and push the code."),
    ("a03", "He didn't liked the new design."),
    ("a04", "I have finished the report yesterday."),
    ("a05", "We was waiting for the review."),
    ("a06", "I am finish the work yesterday."),
    ("a07", "She go to the meeting yesterday."),
    ("a08", "I did not went to the office."),
    ("a09", "There was many problems in the build."),
    ("a10", "Yesterday I meet my friend."),
    ("b01", "Yesterday I worked on the login page."),
    ("b02", "I fixed the bug and pushed the code."),
    ("b03", "He didn't like the new design."),
    ("b04", "I finished the report yesterday."),
    ("b05", "We were waiting for the review."),
    ("b06", "I finished the work yesterday."),
    ("b07", "She went to the meeting yesterday."),
    ("b08", "I did not go to the office."),
    ("b09", "There were many problems in the build."),
    ("b10", "Yesterday I met my friend."),
]


def in_band(item) -> bool:
    return item.level_tag != "i+2" and len(item.sayable_version.split()) <= WORD_CAP


def main() -> int:
    llm = ChatLLM()
    rows = []
    for name, text in CASES:
        items = analyze_turn(text, LEVEL, llm, intent=QUESTION, weaknesses=[])
        row = {
            "case": name,
            "error_case": name.startswith("a"),
            "text": text,
            "feedback": len(items),
            "blocking": sum(1 for item in items if item.severity == "blocking"),
            "sayable_in_band": all(in_band(item) for item in items),
            "items": [
                {
                    "type": item.type,
                    "severity": item.severity,
                    "sayable": item.sayable_version,
                    "levelTag": item.level_tag,
                    "reasonZh": item.reason_zh,
                }
                for item in items
            ],
        }
        rows.append(row)
        print(
            f"{name} feedback={row['feedback']} blocking={row['blocking']}"
            f" in_band={row['sayable_in_band']} | {text}",
            flush=True,
        )

    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")

    wrong = [row for row in rows if row["error_case"]]
    right = [row for row in rows if not row["error_case"]]
    recall = sum(1 for row in wrong if row["feedback"] > 0)
    clean = sum(1 for row in right if row["blocking"] == 0)
    in_band_count = sum(1 for row in rows if row["sayable_in_band"])
    print()
    print(f"error recall: {recall}/{len(wrong)} (target >= 8)")
    print(f"correct without blocking: {clean}/{len(right)} (target 10)")
    print(f"sayable in band: {in_band_count}/{len(rows)} (target >= 18)")
    ok = recall >= 8 and clean == len(right) and in_band_count >= 18
    print("V5a:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
