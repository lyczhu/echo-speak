"""Phase-1 acceptance run: 20 clips through the real providers, one free answer each.

Clips are named a01-a10 (sentences carrying a typical learner error) and b01-b10 (their corrected
versions), so the report separates "real mistakes get feedback" from "correct speech does not".
Run it with DATA_DIR pointing at a throwaway folder to keep the practice library clean.
"""

import json
import statistics
import time
from pathlib import Path

from app.adapters.asr import AudioASR
from app.adapters.assessment import PronunciationAssessment
from app.adapters.llm import ChatLLM
from app.adapters.tts import OnlineTTS
from app.db.repo import Repo
from app.db.seed import seed_scenarios
from app.db.session import SessionLocal
from app.services.drill_service import DrillService

CLIP_DIR = Path("out/acceptance")
REPORT = Path("out/acceptance.json")
TARGET = 20
MAX_MS = 8000
HOTWORDS = [
    "kubernetes",
    "deployment",
    "readiness probe",
    "health check",
    "endpoint",
    "timeout",
    "pod",
    "webhook",
    "nginx",
]


def run_one(service: DrillService, path: Path) -> dict:
    session = service.start_session("dev.standup")
    started = time.perf_counter()
    # Free answer is where the coach produces feedback; repeat_after would measure the assessment
    # provider instead, and its target comes from a previous feedback item.
    result = service.submit_turn(
        session_id=session.id,
        kind="speak_answer",
        audio=path.read_bytes(),
        ext=path.suffix.lstrip("."),
        duration_ms=6000,
    )
    elapsed = round((time.perf_counter() - started) * 1000)
    items = result["feedback"]
    return {
        "file": path.name,
        "error_clip": path.name.startswith("a"),
        "ms": elapsed,
        "feedback": len(items),
        "blocking": sum(1 for item in items if item["severity"] == "blocking"),
        "pending": result["analyzePending"],
        "transcript": result["transcript"],
        "sayable": [item["sayableVersion"] for item in items],
    }


def main() -> int:
    clips = sorted(CLIP_DIR.glob("*.m4a"))
    print(f"clips: {len(clips)}", flush=True)
    if len(clips) < TARGET:
        print(f"only {len(clips)} clips; the acceptance target is {TARGET}", flush=True)
        return 1

    db = SessionLocal()
    seed_scenarios(db)
    service = DrillService(
        Repo(db), AudioASR(), PronunciationAssessment(), OnlineTTS(), ChatLLM(), hotwords=HOTWORDS
    )

    rows = []
    for path in clips:
        row = run_one(service, path)
        rows.append(row)
        print(
            f"{row['file']} {row['ms']}ms feedback={row['feedback']} blocking={row['blocking']}"
            f" pending={row['pending']} | {row['transcript'][:70]}",
            flush=True,
        )

    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")

    wrong = [row for row in rows if row["error_clip"]]
    right = [row for row in rows if not row["error_clip"]]
    times = [row["ms"] for row in rows]
    with_feedback = sum(1 for row in rows if row["feedback"] > 0)
    print()
    print(f"feedback produced: {with_feedback}/{len(rows)} (target >= {int(len(rows) * 0.8)})")
    print(f"  error clips a* with feedback: {sum(1 for r in wrong if r['feedback'])}/{len(wrong)}")
    print(
        f"  correct clips b* with feedback: {sum(1 for r in right if r['feedback'])}/{len(right)}"
    )
    print(f"  error clips with blocking: {sum(1 for r in wrong if r['blocking'])}/{len(wrong)}")
    print(f"  correct clips with blocking: {sum(1 for r in right if r['blocking'])}/{len(right)}")
    print(f"latency ms: median {int(statistics.median(times))}, max {max(times)}")
    print(f"over {MAX_MS} ms: {sum(1 for ms in times if ms > MAX_MS)}")
    print(f"analyze pending: {sum(1 for row in rows if row['pending'])}")
    if right:
        sent = [row for row in right if row["feedback"]]
        print(f"  b* rows carrying feedback: {len(sent)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
