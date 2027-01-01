from fastapi import Depends
from sqlalchemy.orm import Session

from app.adapters.asr import AudioASR
from app.adapters.assessment import PronunciationAssessment
from app.adapters.llm import ChatLLM
from app.adapters.tts import OnlineTTS
from app.db.chat_repo import ChatRepo
from app.db.repo import Repo
from app.db.session import SessionLocal, get_db
from app.services.chat_service import ChatService
from app.services.drill_service import DrillService
from app.services.review_service import ReviewService

asr = AudioASR()
assessment = PronunciationAssessment()
tts = OnlineTTS()
llm = ChatLLM()


def get_service(db: Session = Depends(get_db)) -> DrillService:
    return DrillService(Repo(db), asr, assessment, tts, llm)


def get_review_service(db: Session = Depends(get_db)) -> ReviewService:
    return ReviewService(Repo(db), asr, assessment, tts)


def get_chat_service(db: Session = Depends(get_db)) -> ChatService:
    return ChatService(ChatRepo(db), asr, assessment, tts, llm)


def review_chat_task(session_id: str) -> None:
    """The review is off the critical path: closing must answer even when the coach is down."""
    db = SessionLocal()
    try:
        ChatService(ChatRepo(db), asr, assessment, tts, llm).store_review(session_id)
    finally:
        db.close()


def analyze_turn_task(turn_id: str) -> None:
    """Background analysis runs after the response, outside the request's database session."""
    db = SessionLocal()
    try:
        service = DrillService(Repo(db), asr, assessment, tts, llm)
        service.complete_analysis(turn_id)
    finally:
        db.close()


def analyze_review_task(turn_id: str) -> None:
    db = SessionLocal()
    try:
        service = ReviewService(Repo(db), asr, assessment, tts)
        service.complete_review(turn_id)
    finally:
        db.close()
