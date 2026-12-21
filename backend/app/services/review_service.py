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
        assessment = None
        assessment_skipped = False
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
                assessment_skipped = True
        pitch = None
        if assessment is not None:
            pitch = pick_phoneme(
                [
                    (word.word, word.score, [phone.score for phone in word.phonemes])
                    for word in assessment.words
                ]
            )
        recalled = retell_ok(asr_result.text, chunk.text_en)

        feedback = []
        if not recalled:
            feedback.append({"type": "fluency", "reasonZh": "和原句差得有点多，再听一遍"})
        if pitch:
            feedback.append({"type": "pronunciation", "reasonZh": f"{pitch[0]} 里有音没读准"})
        # Recall is what the schedule tracks: getting the words back is a pass, a misread phone only
        # costs a little ease, and a different sentence means the sentence is not learned yet.
        if assessment_skipped:
            quality = 3 if recalled else 2
        else:
            quality = 4 if recalled and not pitch else 3 if recalled else 2
        self.repo.review_chunk(chunk.id, quality)
        if pitch:
            self.repo.bump_weakness("phoneme", phoneme_key(*pitch))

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
            assessment=assessment.model_dump() if assessment else None,
        )
        self.repo.update_session(session.id, status="completed", ended_at=naive_utcnow())

        return {
            "turnId": turn.id,
            "transcript": asr_result.text,
            "retellOk": recalled,
            "assessmentSkipped": assessment_skipped,
            "feedback": feedback,
            "remaining": len(self.repo.due_chunks()),
        }
