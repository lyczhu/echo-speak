from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Response,
    UploadFile,
)
from pydantic import BaseModel

from app.deps import analyze_turn_task, get_service
from app.services.drill_service import DrillService

router = APIRouter(prefix="/api")


class SessionIn(BaseModel):
    # Omitted by the home screen: the server then continues the scene rotation on its own.
    scenarioSlug: str | None = None


class ManualIn(BaseModel):
    manual: str
    dimension: str = "listening"


class LevelIn(BaseModel):
    level: int
    skipped: bool = False
    pool: list[str] | None = None
    recalibrate: bool = False


class PoolIn(BaseModel):
    scenarioPool: list[str]


class TranscriptIn(BaseModel):
    text: str


@router.post("/sessions")
def create_session(body: SessionIn, service: DrillService = Depends(get_service)) -> dict:
    try:
        session = service.start_session(body.scenarioSlug)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    return {"sessionId": session.id, "difficulty": session.difficulty}


@router.get("/sessions/{session_id}/next")
def next_task(session_id: str, service: DrillService = Depends(get_service)) -> dict:
    try:
        return service.next_task(session_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("/sessions/{session_id}/hint")
def hint(session_id: str, service: DrillService = Depends(get_service)) -> dict:
    try:
        return service.hint(session_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/turns")
def submit_turn(
    background: BackgroundTasks,
    audio: UploadFile = File(...),
    session_id: str = Form(alias="sessionId"),
    kind: str = Form(...),
    duration_ms: int = Form(alias="durationMs"),
    assisted: bool = Form(False),
    service: DrillService = Depends(get_service),
) -> dict:
    # A plain def runs the whole blocking provider chain in the threadpool, so one submission
    # cannot stall every other request on the event loop.
    data = audio.file.read()
    ext = (audio.filename or "clip.webm").rsplit(".", 1)[-1].lower()
    try:
        result = service.submit_turn(
            session_id=session_id,
            kind=kind,
            audio=data,
            ext=ext,
            duration_ms=duration_ms,
            assisted=assisted,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if result["analyzePending"]:
        # The coach and the assessment finish after the response; the client polls the feedback.
        background.add_task(analyze_turn_task, result["turnId"])
    return result


@router.get("/turns/{turn_id}/feedback")
def feedback(turn_id: str, service: DrillService = Depends(get_service)) -> dict:
    try:
        return service.get_feedback(turn_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.patch("/turns/{turn_id}/transcript")
def edit_transcript(
    turn_id: str, body: TranscriptIn, service: DrillService = Depends(get_service)
) -> dict:
    try:
        return service.edit_transcript(turn_id, body.text)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/sessions/{session_id}/summary")
def summary(session_id: str, service: DrillService = Depends(get_service)) -> dict:
    try:
        return service.session_summary(session_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.patch("/sessions/{session_id}")
def finish(session_id: str, service: DrillService = Depends(get_service)) -> dict:
    return service.finish_session(session_id)


@router.post("/sessions/{session_id}/misunderstood")
def misunderstood(session_id: str, service: DrillService = Depends(get_service)) -> dict:
    try:
        return service.report_misunderstood(session_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.get("/library")
def library(service: DrillService = Depends(get_service)) -> dict:
    return service.library()


@router.get("/library/chunks")
def library_chunks(
    limit: int = 20, offset: int = 0, service: DrillService = Depends(get_service)
) -> dict:
    if not 1 <= limit <= 100 or offset < 0:
        raise HTTPException(400, "limit must be 1-100 and offset >= 0")
    return service.library_chunks(limit=limit, offset=offset)


@router.get("/settings")
def settings_view(service: DrillService = Depends(get_service)) -> dict:
    return service.settings_view()


@router.patch("/settings")
def adjust(body: ManualIn, service: DrillService = Depends(get_service)) -> dict:
    if body.dimension not in ("listening", "speaking"):
        raise HTTPException(400, f"unknown dimension {body.dimension}")
    return service.adjust_level(body.manual, dimension=body.dimension)


@router.patch("/settings/pool")
def update_pool(body: PoolIn, service: DrillService = Depends(get_service)) -> dict:
    return service.update_scenario_pool(body.scenarioPool)


@router.get("/tts")
def tts_audio(
    text: str, rate: float = 1.0, service: DrillService = Depends(get_service)
) -> Response:
    audio, mime = service.tts.speak(text, rate=rate)
    return Response(content=audio, media_type=mime)


@router.post("/onboard")
def onboard(body: LevelIn, service: DrillService = Depends(get_service)) -> dict:
    return service.complete_onboard(
        body.level, skipped=body.skipped, pool=body.pool, recalibrate=body.recalibrate
    )
