import array
import subprocess
import tempfile
import uuid
from pathlib import Path

from app.settings import settings

# Peak amplitude (16-bit) below which a clip counts as never spoken into. Microphone noise stays
# far under it while speech peaks an order of magnitude higher, so one number covers phone mics
# without needing a per-device calibration.
SILENCE_PEAK = 500

# A real answer is tens of kilobytes; below this nothing is decodable and the provider call would
# fail with a 500 instead of telling the learner the recording was empty.
MIN_AUDIO_BYTES = 1024

# The provider rejects a clip nobody spoke into; the learner only needs to know it was empty.
EMPTY_TAKE = "没有录到声音，请再说一次"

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


def peak_of(pcm: bytes) -> int:
    """Loudest 16-bit sample in raw PCM, which is all it takes to tell silence from speech."""
    samples = array.array("h")
    samples.frombytes(pcm[: len(pcm) // 2 * 2])
    return max((abs(value) for value in samples), default=0)


def to_pcm16k(data: bytes, ext: str) -> bytes:
    """16 kHz / 16-bit / mono raw PCM, the only shape the assessment service accepts."""
    return _run_ffmpeg(
        data, ext, ["-f", "s16le", "-acodec", "pcm_s16le", "-ac", "1", "-ar", "16000", "-"]
    )


def silent(audio: bytes, ext: str) -> bool:
    """Whether the clip decodes to silence. A clip that will not decode at all is not silent: the
    failure belongs to the provider then, and saying nothing was recorded would mislead."""
    try:
        return peak_of(to_pcm16k(audio, ext)) < SILENCE_PEAK
    except RuntimeError:
        return False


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
