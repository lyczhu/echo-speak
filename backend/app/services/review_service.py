from pathlib import Path
from urllib.parse import quote

from app.adapters.errors import ProviderError
from app.adapters.types import ASRProvider, AssessmentProvider, TTSProvider
from app.db.models import naive_utcnow
from app.db.repo import Repo
from app.domain.drill import SPEED_BY_LEVEL, retell_ok
from app.domain.weakness import phoneme_key, pick_phoneme
from app.lib.audio import (
    EMPTY_TAKE,
    MIN_AUDIO_BYTES,
    SILENCE_PEAK,
    peak_of,
    silent,
    store_audio,
    to_pcm16k,
)
from app.lib.cost import asr_cost, assessment_cost
from app.lib.log import log_provider

# A review is hearing a sentence you already own, saying it back, and finding out how close you
# are. It has no coach and no scene: wording is not up for rewriting, only recall and pronunciation.
REVIEW_TURN_KIND = "chunk_review"


class ReviewService:
    def __init__(
        self,
        repo: Repo,
        asr: ASRProvider,
        assessment: AssessmentProvider,
        tts: TTSProvider,
        hotwords: list[str] | None = None,
    ) -> None:
        self.repo = repo
        self.asr = asr
        self.assessment = assessment
        self.tts = tts
        self.hotwords = hotwords or []

    def next_chunk(self) -> dict:
        due = self.repo.due_chunks()
        if not due:
            return {"done": True, "remaining": 0}
        chunk = due[0]
        # A review is heard before it is said: the clip's speed follows the listening level,
        # the same axis that drives a drill's question audio.
        rate = SPEED_BY_LEVEL[self.repo.ensure_user().listening_level]
        # Warm the clip the same way a task does, so the first tap is instant.
        audio_unavailable = False
        try:
            self.tts.speak(chunk.text_en, rate=rate)
        except ProviderError:
            # A review can still be read aloud by the learner; the client shows the sentence.
            audio_unavailable = True
        return {
            "done": False,
            "chunkId": chunk.id,
            "textEn": chunk.text_en,
            "audioUrl": ""
            if audio_unavailable
            else f"/api/tts?text={quote(chunk.text_en)}&rate={rate}",
            "audioUnavailable": audio_unavailable,
            "remaining": len(due),
        }

    def submit_turn(self, *, chunk_id: str, audio: bytes, ext: str, duration_ms: int) -> dict:
        """Fast stage: the transcript and the recall verdict return now; the pronunciation score
        and the SM-2 move run in complete_review so the learner is not held behind them."""
        chunk = self.repo.find_chunk(chunk_id)
        if chunk is None:
            raise ValueError(f"unknown chunk {chunk_id}")
        if len(audio) < MIN_AUDIO_BYTES:
            raise ValueError(EMPTY_TAKE)
        path, mime = store_audio(audio, ext)
        with log_provider(
            self.repo.s,
            provider=self.asr.name,
            model=self.asr.model,
            input_units=len(audio),
            cost_estimate=asr_cost(len(audio)),
        ):
            try:
                asr_result = self.asr.transcribe(audio, ext=ext, hotwords=self.hotwords)
            except ProviderError as exc:
                # Same split as the drill: a clip nobody spoke into is the learner's retry, a
                # provider that fails on real speech is an outage.
                if silent(audio, ext):
                    raise ValueError(EMPTY_TAKE) from exc
                raise

        pcm = to_pcm16k(audio, ext)
        if peak_of(pcm) < SILENCE_PEAK:
            raise ValueError(EMPTY_TAKE)
        recalled = retell_ok(asr_result.text, chunk.text_en, min_coverage=1.0)

        # A review take is its own session: it has no turn order and must not feed the drill's
        # level logic, which reads only listening turns.
        session = self.repo.insert_session(
            scenario_id=None,
            difficulty=self.repo.ensure_user().speaking_level,
            type="review",
        )
        turn = self.repo.insert_turn(
            session_id=session.id,
            index=0,
            kind=REVIEW_TURN_KIND,
            audio_path=str(path),
            audio_mime=mime,
            audio_ms=duration_ms,
            transcript=asr_result.text,
            target_text=chunk.text_en,
            retell_ok=recalled,
            analyze_pending=True,
        )
        self.repo.update_session(session.id, status="completed", ended_at=naive_utcnow())

        return {
            "turnId": turn.id,
            "transcript": asr_result.text,
            "retellOk": recalled,
            "assessmentSkipped": False,
            "analyzePending": True,
            "feedback": [],
            "remaining": len(self.repo.due_chunks()),
        }

    def complete_review(self, turn_id: str) -> bool:
        """Background stage: score the take, move the SM-2 schedule, name the missed phone."""
        turn = self.repo.find_turn(turn_id)
        if turn is None:
            raise ValueError(f"unknown turn {turn_id}")
        if not turn.analyze_pending or turn.kind != REVIEW_TURN_KIND:
            return False
        chunk = self.repo.chunk_by_text(turn.target_text or "")
        if chunk is None:
            self.repo.update_turn(turn_id, analyze_pending=False)
            return False

        assessment = None
        pitch = None
        if turn.audio_path:
            path = Path(turn.audio_path)
            if path.exists():
                pcm = to_pcm16k(path.read_bytes(), path.suffix.lstrip("."))
                with log_provider(
                    self.repo.s,
                    provider=self.assessment.name,
                    model=self.assessment.model,
                    input_units=len(pcm) // 32_000,
                    cost_estimate=assessment_cost(),
                ):
                    try:
                        assessment = self.assessment.assess_sentence(pcm, chunk.text_en)
                    except ProviderError:
                        # Recall is still measurable when pronunciation is not; keep the review.
                        pass
                if assessment is not None:
                    pitch = pick_phoneme(
                        [
                            (word.word, word.score, [phone.score for phone in word.phonemes])
                            for word in assessment.words
                        ]
                    )

        recalled = bool(turn.retell_ok)
        rows = []
        if not recalled:
            rows.append(
                {
                    "turn_id": turn_id,
                    "type": "fluency",
                    "severity": "blocking",
                    "span": chunk.text_en,
                    "sayable_version": chunk.text_en,
                    "reason_zh": "和原句差得有点多，再听一遍",
                    "level_tag": "i",
                    "show_in_repeat": False,
                }
            )
        if pitch:
            rows.append(
                {
                    "turn_id": turn_id,
                    "type": "pronunciation",
                    "severity": "noticeable",
                    "span": pitch[0],
                    "sayable_version": chunk.text_en,
                    "reason_zh": f"{pitch[0]} 里有音没读准",
                    "level_tag": "i",
                    "show_in_repeat": False,
                }
            )
        self.repo.insert_feedback(rows)
        # Recall is what the schedule tracks: getting the words back is a pass, a misread phone only
        # costs a little ease, and a different sentence means the sentence is not learned yet.
        if assessment is None:
            quality = 3 if recalled else 2
        else:
            quality = 4 if recalled and not pitch else 3 if recalled else 2
        self.repo.review_chunk(chunk.id, quality)
        if pitch:
            self.repo.bump_weakness("phoneme", phoneme_key(*pitch))
        self.repo.update_turn(
            turn_id,
            assessment=assessment.model_dump() if assessment else None,
            analyze_pending=False,
        )
        return True
