from collections.abc import Iterator
from typing import Protocol

from pydantic import BaseModel, Field


class WordTimestamp(BaseModel):
    word: str
    start_ms: int
    end_ms: int
    confidence: float


class Phoneme(BaseModel):
    expected: str
    actual: str = ""
    score: float = 0.0


class WordAssessment(BaseModel):
    word: str
    score: float
    phonemes: list[Phoneme] = Field(default_factory=list)


class SentenceAssessment(BaseModel):
    overall: float
    accuracy: float | None = None
    fluency: float | None = None
    completeness: float | None = None
    words: list[WordAssessment] = Field(default_factory=list)


class ASRResult(BaseModel):
    text: str
    words: list[WordTimestamp] = Field(default_factory=list)
    # Absent for vendors that do not report it; callers must treat None as "confidence unknown".
    confidence: float | None = None


class ASRProvider(Protocol):
    def transcribe(
        self, audio: bytes, *, ext: str, hotwords: list[str] | None = None
    ) -> ASRResult: ...


class AssessmentProvider(Protocol):
    def assess_sentence(self, pcm: bytes, ref_text: str) -> SentenceAssessment: ...


class TTSProvider(Protocol):
    # Voice is fixed by the adapter; callers only pick a speaking rate.
    def speak(self, text: str, *, rate: float) -> tuple[bytes, str]: ...


class LLMProvider(Protocol):
    def json(self, system: str, user: str, schema: type[BaseModel]) -> BaseModel: ...

    def stream(
        self, system: str, messages: list[dict], *, temperature: float = 0.7
    ) -> Iterator[str]: ...
