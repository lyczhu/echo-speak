import base64
import hashlib
import hmac
import json
import random
import time
import urllib.parse
import uuid

import websocket

from app.adapters.errors import ProviderError, to_provider_error
from app.adapters.types import Phoneme, SentenceAssessment, WordAssessment
from app.settings import settings

REC_MODE_STREAM = 0
VOICE_FORMAT_PCM = 0
# 40 ms packets: 1280 bytes of 16 kHz / 16-bit mono. The service also keeps waiting for audio
# until a text frame declares the stream over, so both the chunk size and the end marker matter.
CHUNK_BYTES = 1280
END_MARKER = '{"type": "end"}'
# 1.0 is the most lenient age band and keeps mispronounced words above the pass line.
SCORE_COEFF = 3.5
TIMEOUT_SECONDS = 30


def signed_url(
    *,
    secret_id: str,
    secret_key: str,
    app_id: str,
    ref_text: str,
    eval_mode: int,
    rec_mode: int = REC_MODE_STREAM,
    timestamp: int | None = None,
    nonce: int | None = None,
    voice_id: str | None = None,
) -> str:
    ts = timestamp or int(time.time())
    params: dict[str, str | int] = {
        "secretid": secret_id,
        "timestamp": ts,
        "expired": ts + 3600,
        "nonce": nonce or random.randint(1, 10**9 - 1),
        "server_engine_type": settings.assessment_engine,
        "voice_id": voice_id or uuid.uuid4().hex,
        "voice_format": VOICE_FORMAT_PCM,
        "eval_mode": eval_mode,
        "rec_mode": rec_mode,
        "text_mode": 0,
        "ref_text": ref_text,
        "score_coeff": SCORE_COEFF,
    }
    # The signature covers host plus path plus the sorted query left raw; only the outgoing URL
    # is encoded. Leaving '+' and '=' literal in the signature causes intermittent auth errors.
    origin = f"{settings.assessment_host}{settings.assessment_path}/{app_id}?" + "&".join(
        f"{k}={params[k]}" for k in sorted(params)
    )
    params["signature"] = base64.b64encode(
        hmac.new(secret_key.encode(), origin.encode(), hashlib.sha1).digest()
    ).decode()
    query = "&".join(f"{k}={urllib.parse.quote(str(v), safe='')}" for k, v in params.items())
    return f"wss://{settings.assessment_host}{settings.assessment_path}/{app_id}?{query}"


def chunks(pcm: bytes, size: int = CHUNK_BYTES) -> list[bytes]:
    return [pcm[at : at + size] for at in range(0, len(pcm), size)]


def send_pace_seconds() -> float:
    """20 ms halves the wall time of a real-time push with identical scores; 0 drops long clips,
    so the floor stays at 20 even if the setting asks for less."""
    return max(20, settings.assessment_pace_ms) / 1000


def normalize_soe(payload: dict) -> SentenceAssessment:
    """Word scores are 0-100 everywhere; phone scores and the top-level accuracy are 0-1 in word
    mode but already 0-100 in sentence mode, so anything at or below 1 is treated as a fraction."""

    def pct(value: object) -> float | None:
        if value is None:
            return None
        number = float(value)
        return round(number * 100) if number <= 1 else round(number)

    result = payload.get("result") or {}
    words = []
    for node in result.get("Words") or []:
        phonemes = [
            Phoneme(
                expected=(phone.get("ReferencePhone") or "").strip(),
                actual=(phone.get("Phone") or "").strip(),
                score=pct(phone.get("PronAccuracy") or 0),
            )
            for phone in node.get("PhoneInfos") or []
        ]
        words.append(
            WordAssessment(
                word=(node.get("Word") or "").strip().lower(),
                score=float(node.get("PronAccuracy") or 0),
                phonemes=phonemes,
            )
        )

    return SentenceAssessment(
        overall=float(result.get("SuggestedScore") or 0),
        accuracy=pct(result.get("PronAccuracy")),
        fluency=pct(result.get("PronFluency")),
        completeness=pct(result.get("PronCompletion")),
        words=words,
    )


def _assess_once(pcm: bytes, ref_text: str) -> dict:
    url = signed_url(
        secret_id=settings.require("assessment_secret_id"),
        secret_key=settings.require("assessment_secret_key"),
        app_id=settings.require("assessment_app_id"),
        ref_text=ref_text,
        # Sentence mode: word mode (4) drops the stream when ref_text has more than one word,
        # and the repeat turn is always a whole sentence.
        eval_mode=1,
    )
    ws = websocket.create_connection(url, timeout=TIMEOUT_SECONDS)
    try:
        for frame in chunks(pcm):
            ws.send_binary(frame)
            time.sleep(send_pace_seconds())
        ws.send(END_MARKER)
        while True:
            raw = ws.recv()
            if not raw:
                raise ProviderError(
                    "assessment", "closed", False, "connection closed before a final result"
                )
            payload = json.loads(raw)
            if payload.get("code"):
                raise to_provider_error(
                    "assessment", {"code": payload["code"], "message": payload.get("message")}
                )
            if payload.get("final") == 1:
                return payload
    except websocket.WebSocketTimeoutException as exc:
        raise to_provider_error(
            "assessment", {"code": "timeout", "message": "no final result in 30 s"}
        ) from exc
    except (websocket.WebSocketException, OSError) as exc:
        # The service drops the socket on unusable input (an over-long clip, a bad ref_text).
        raise ProviderError("assessment", "socket", True, str(exc)[:200]) from exc
    finally:
        ws.close()


class PronunciationAssessment:
    name = "assessment"

    @property
    def model(self) -> str:
        return settings.assessment_engine

    def assess_sentence(self, pcm: bytes, ref_text: str) -> SentenceAssessment:
        return normalize_soe(_assess_once(pcm, ref_text))
