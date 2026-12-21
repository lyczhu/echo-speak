"""Pre-render every possible task sentence so /next hits the TTS cache.

Run from backend/: uv run python -m scripts.warm_tts [--workers 4] [--no-missing-only]
"""

import argparse
import itertools
from concurrent.futures import ThreadPoolExecutor, as_completed

from app.adapters.errors import ProviderError
from app.adapters.tts import OnlineTTS
from app.db.repo import Repo
from app.db.session import SessionLocal
from app.domain.drill import SPEED_BY_LEVEL


def task_sentences(scenarios) -> list[tuple[str, float]]:
    """Every sentence pick_prompt can serve: each template with every slot combination,
    deduped, at the speed of its level."""
    seen: set[tuple[str, float]] = set()
    pairs: list[tuple[str, float]] = []
    for scenario in scenarios:
        for prompt in scenario.prompts:
            rate = SPEED_BY_LEVEL[prompt["level"]]
            slots = prompt.get("slots") or {}
            names = list(slots)
            for combo in itertools.product(*(slots[name] for name in names)):
                text = prompt["template"].format(**dict(zip(names, combo)))
                if (text, rate) not in seen:
                    seen.add((text, rate))
                    pairs.append((text, rate))
    return pairs


def main() -> None:
    parser = argparse.ArgumentParser(description="Warm the task TTS cache.")
    parser.add_argument("--workers", type=int, default=4, help="parallel syntheses")
    parser.add_argument(
        "--missing-only",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="skip sentences already cached (default)",
    )
    args = parser.parse_args()

    db = SessionLocal()
    try:
        scenarios = Repo(db).list_scenarios()
    finally:
        db.close()

    tts = OnlineTTS()
    pairs = task_sentences(scenarios)
    if args.missing_only:
        pairs = [(text, rate) for text, rate in pairs if not tts.cache_path(text, rate).exists()]
    print(f"{len(pairs)} sentences to render")

    def warm(pair: tuple[str, float]) -> None:
        tts.speak(pair[0], rate=pair[1])

    failed = 0
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(warm, pair) for pair in pairs]
        for future in as_completed(futures):
            try:
                future.result()
            except ProviderError as exc:
                failed += 1
                print(f"failed: {exc}")
    print(f"{len(pairs) - failed}/{len(pairs)} sentences ready")


if __name__ == "__main__":
    main()
