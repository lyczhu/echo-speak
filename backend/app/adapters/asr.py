import base64

import httpx

from app.adapters.errors import to_provider_error
from app.adapters.types import ASRResult
from app.lib.audio import to_mp3
from app.settings import settings

TIMEOUT_SECONDS = 60


class AudioASR:
    name = "asr"

    def __init__(self) -> None:
        self.model = settings.asr_model
        self.url = f"{settings.asr_base_url}{settings.asr_path}"

    def transcribe(self, audio: bytes, *, ext: str, hotwords: list[str] | None = None) -> ASRResult:
        # The endpoint takes mp3 or wav while browsers record webm or mp4, so anything else is
        # normalised here rather than leaking container handling into the caller.
        if ext not in ("mp3", "wav"):
            audio = to_mp3(audio, ext)
            ext = "mp3"

        # The product drills English only; left to auto-detect, short unclear clips come back as
        # other languages (a Thai transcript for an English reading), so the language is pinned.
        payload: dict = {
            "model": self.model,
            "input": {
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "input_audio",
                                "input_audio": {
                                    "data": f"data:audio/{ext};base64,"
                                    + base64.b64encode(audio).decode()
                                },
                            }
                        ],
                    }
                ]
            },
            "parameters": {"format": ext, "language_hints": ["en"]},
        }
        # A weak weight makes the transcript worse (engine logs -> net engine logs in the probe),
        # so the weight is a setting rather than a per-call argument.
        if hotwords:
            payload["parameters"]["vocabulary"] = {
                word: settings.asr_hotword_weight for word in hotwords
            }

        try:
            resp = httpx.post(
                self.url,
                headers={"Authorization": f"Bearer {settings.require('asr_api_key')}"},
                json=payload,
                timeout=TIMEOUT_SECONDS,
            )
        except httpx.HTTPError as exc:
            raise to_provider_error("asr", {"code": "network", "message": str(exc)}) from exc

        if resp.status_code != 200:
            raise to_provider_error("asr", {"status": resp.status_code, "message": resp.text[:300]})

        sentence = (resp.json() or {}).get("sentence") or {}
        # Word timings come back without a confidence and nothing reads them, so only the
        # transcript is kept. Confidence is optional because the field is vendor-specific: when
        # it is absent the low-confidence retry rule cannot fire, which is safer than guessing.
        raw_conf = sentence.get("confidence")
        return ASRResult(
            text=(sentence.get("text") or "").strip(),
            confidence=float(raw_conf) if isinstance(raw_conf, (int, float)) else None,
        )
