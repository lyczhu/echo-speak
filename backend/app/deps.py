from fastapi import Depends
from sqlalchemy.orm import Session

from app.adapters.asr import QwenAudioASR
from app.adapters.assessment import SoeAssessment
from app.adapters.llm import DeepSeekLLM
from app.adapters.tts import EdgeTTS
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

asr = QwenAudioASR()
assessment = SoeAssessment()
tts = EdgeTTS()
llm = DeepSeekLLM()


def get_service(db: Session = Depends(get_db)) -> DrillService:
    return DrillService(Repo(db), asr, assessment, tts, llm, hotwords=HOTWORDS)
