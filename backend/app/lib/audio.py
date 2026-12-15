import subprocess
import tempfile
import uuid
from pathlib import Path

from app.settings import settings

MIME = {
    "webm": "audio/webm",
    "mp4": "audio/mp4",
    "m4a": "audio/mp4",
    "wav": "audio/wav",
    "mp3": "audio/mpeg",
}


def _run_ffmpeg(data: bytes, ext: str, output_args: list[str]) -> bytes:
    """Goes through a temp file because iOS records mp4 with its moov atom at the end,
    which ffmpeg cannot seek on stdin."""
    src = Path(tempfile.gettempdir()) / f"echo-{uuid.uuid4().hex}.{ext}"
    src.write_bytes(data)
    try:
        proc = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(src), *output_args],
            capture_output=True,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"ffmpeg failed: {proc.stderr.decode(errors='replace')[:300]}")
        if not proc.stdout:
            raise RuntimeError("ffmpeg produced no audio")
        return proc.stdout
    finally:
        src.unlink(missing_ok=True)


def to_pcm16k(data: bytes, ext: str) -> bytes:
    """16 kHz / 16-bit / mono raw PCM, the only shape the assessment service accepts."""
    return _run_ffmpeg(
        data, ext, ["-f", "s16le", "-acodec", "pcm_s16le", "-ac", "1", "-ar", "16000", "-"]
    )


def to_mp3(data: bytes, ext: str) -> bytes:
    """The ASR endpoint takes mp3 or wav while browsers record webm or mp4, so normalise here
    rather than leaking container handling into the caller."""
    return _run_ffmpeg(
        data, ext, ["-f", "mp3", "-acodec", "libmp3lame", "-ac", "1", "-ar", "16000", "-"]
    )


def store_audio(data: bytes, ext: str) -> tuple[Path, str]:
    target_dir = settings.data_dir / "audio"
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{uuid.uuid4().hex}.{ext}"
    path.write_bytes(data)
    return path, MIME.get(ext, "application/octet-stream")
