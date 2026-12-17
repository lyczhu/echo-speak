"""Delete stored clips that no turn points at.

Uploading a take writes it under the data directory's audio folder and records the path on the
turn; anything else in that folder is left over from builds that also copied the TTS cache there.
Run from backend/: uv run python -m scripts.prune_audio [--apply] [--tts]
"""

import argparse
from pathlib import Path

from sqlalchemy import select

from app.db.models import Turn
from app.db.session import SessionLocal
from app.settings import settings


def referenced_names(session) -> set[str]:
    """File names a turn still points at; the database is the only owner of a stored take."""
    paths = session.scalars(select(Turn.audio_path)).all()
    return {Path(path).name for path in paths if path}


def unreferenced(audio_dir: Path, keep: set[str]) -> list[Path]:
    if not audio_dir.is_dir():
        return []
    return sorted(path for path in audio_dir.iterdir() if path.is_file() and path.name not in keep)


def clear_cache(cache_dir: Path, apply: bool) -> int:
    files = [path for path in cache_dir.iterdir() if path.is_file()] if cache_dir.is_dir() else []
    if apply:
        for path in files:
            path.unlink(missing_ok=True)
    return len(files)


def main() -> None:
    parser = argparse.ArgumentParser(description="Delete stored clips no turn points at.")
    parser.add_argument("--apply", action="store_true", help="delete instead of only reporting")
    parser.add_argument("--tts", action="store_true", help="also clear the TTS cache")
    args = parser.parse_args()

    audio_dir = settings.data_dir / "audio"
    with SessionLocal() as session:
        keep = referenced_names(session)
    leftovers = unreferenced(audio_dir, keep)
    freed = sum(path.stat().st_size for path in leftovers)
    print(f"{len(keep)} referenced, {len(leftovers)} unreferenced ({freed / 1e6:.1f} MB)")
    if args.apply:
        for path in leftovers:
            path.unlink(missing_ok=True)
        print("deleted" if leftovers else "nothing to delete")
    else:
        print("dry run; pass --apply to delete")

    if args.tts:
        cached = clear_cache(settings.data_dir / "tts", args.apply)
        print(f"{cached} cached TTS clips" + ("" if args.apply else " would be cleared"))


if __name__ == "__main__":
    main()
