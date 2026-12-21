import asyncio
import concurrent.futures
import hashlib
from pathlib import Path

import edge_tts

from app.adapters.errors import ProviderError
from app.settings import settings

ATTEMPTS = 3


def rate_to_percent(rate: float) -> str:
    """Map a 0.75-1.0 speed factor onto the relative percentage the service expects."""
    return f"{round((rate - 1) * 100):+d}%"


def _run(coro):
    """edge-tts is asyncio-only; a sync call inside an event loop needs its own loop."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


class OnlineTTS:
    name = "tts"

    def cache_path(self, text: str, rate: float) -> Path:
        key = hashlib.sha1(f"{text}|{settings.tts_voice}|{rate}".encode()).hexdigest()
        return settings.data_dir / "tts" / f"{key}.mp3"

    def speak(self, text: str, *, rate: float = 1.0) -> tuple[bytes, str]:
        cache = self.cache_path(text, rate)
        cache.parent.mkdir(parents=True, exist_ok=True)
        if cache.exists():
            return cache.read_bytes(), "audio/mpeg"

        audio = _run(self._synth(text, rate_to_percent(rate)))
        cache.write_bytes(audio)
        return audio, "audio/mpeg"

    async def _synth(self, text: str, rate: str) -> bytes:
        last: Exception | None = None
        for attempt in range(ATTEMPTS):
            try:
                communicate = edge_tts.Communicate(text, settings.tts_voice, rate=rate)
                chunks = [
                    chunk["data"]
                    async for chunk in communicate.stream()
                    if chunk["type"] == "audio"
                ]
                if not chunks:
                    raise RuntimeError("edge-tts returned no audio")
                return b"".join(chunks)
            except Exception as exc:  # noqa: BLE001
                last = exc
                await asyncio.sleep(1 + attempt)
        raise ProviderError(
            "tts", "synth-failed", True, f"edge-tts failed after {ATTEMPTS} attempts: {last}"
        )
