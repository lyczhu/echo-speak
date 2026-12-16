from fastapi import Depends
from sqlalchemy.orm import Session

from app.adapters.asr import AudioASR
from app.adapters.assessment import PronunciationAssessment
from app.adapters.llm import ChatLLM
from app.adapters.tts import OnlineTTS
from app.db.repo import Repo
from app.db.session import get_db
from app.services.drill_service import DrillService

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
