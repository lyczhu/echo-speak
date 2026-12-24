from fastapi import Depends
from sqlalchemy.orm import Session

from app.adapters.asr import AudioASR
from app.adapters.assessment import PronunciationAssessment
from app.adapters.llm import ChatLLM
from app.adapters.tts import OnlineTTS
from app.db.repo import Repo
from app.db.session import SessionLocal, get_db
from app.services.drill_service import DrillService
from app.services.review_service import ReviewService

HOTWORDS = [
    "kubernetes",
    "deployment",
    "readiness probe",
    "health check",
    "endpoint",
    "timeout",
    "pod",
    "webhook",
    "nginx",
]

asr = AudioASR()
assessment = PronunciationAssessment()
tts = OnlineTTS()
llm = ChatLLM()


def get_service(db: Session = Depends(get_db)) -> DrillService:
    return DrillService(Repo(db), asr, assessment, tts, llm, hotwords=HOTWORDS)


def get_review_service(db: Session = Depends(get_db)) -> ReviewService:
    return ReviewService(Repo(db), asr, assessment, tts, hotwords=HOTWORDS)


def analyze_turn_task(turn_id: str) -> None:
    """Background analysis runs after the response, outside the request's database session."""
    db = SessionLocal()
    try:
        service = DrillService(Repo(db), asr, assessment, tts, llm, hotwords=HOTWORDS)
        service.complete_analysis(turn_id)
    finally:
        db.close()


def analyze_review_task(turn_id: str) -> None:
    db = SessionLocal()
    try:
        service = ReviewService(Repo(db), asr, assessment, tts, hotwords=HOTWORDS)
        service.complete_review(turn_id)
    finally:
        db.close()
