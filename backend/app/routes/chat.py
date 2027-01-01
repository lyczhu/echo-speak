import json
from collections.abc import Iterable, Iterator

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.deps import get_chat_service, review_chat_task
from app.services.chat_service import ChatService

router = APIRouter(prefix="/api/chat")


class OpenIn(BaseModel):
    mode: str = "roleplay"
    scenarioSlug: str | None = None


class InterruptIn(BaseModel):
    turnId: str = ""


class TranscriptIn(BaseModel):
    text: str


class TranslateIn(BaseModel):
    text: str


def sse(events: Iterable[dict]) -> Iterator[str]:
    """One frame per event, in the order the service produced them: the client starts playing the
    first sentence as soon as its frame lands."""
    for item in events:
        yield f"event: {item['event']}\ndata: {json.dumps(item['data'], ensure_ascii=False)}\n\n"


@router.post("/sessions")
def open_session(body: OpenIn, service: ChatService = Depends(get_chat_service)) -> dict:
    try:
        return service.open(body.mode, body.scenarioSlug)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.get("/scenarios")
def scenarios(service: ChatService = Depends(get_chat_service)) -> dict:
    return service.scenarios()


@router.get("/sessions")
def recent(limit: int = 10, service: ChatService = Depends(get_chat_service)) -> dict:
    if not 1 <= limit <= 50:
        raise HTTPException(400, "limit must be 1-50")
    return service.recent(limit=limit)


@router.post("/sessions/{session_id}/extend")
def extend(session_id: str, service: ChatService = Depends(get_chat_service)) -> dict:
    try:
        return service.extend(session_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/sessions/{session_id}/utterances")
def submit_utterance(
    session_id: str,
    audio: UploadFile = File(...),
    utterance_id: str = Form(alias="utteranceId"),
    duration_ms: int = Form(alias="durationMs"),
    service: ChatService = Depends(get_chat_service),
):
    # A plain def keeps the blocking provider chain off the event loop; the generator is consumed
    # in that same threadpool worker, so the stream never touches the loop either.
    data = audio.file.read()
    ext = (audio.filename or "clip.webm").rsplit(".", 1)[-1].lower()
    try:
        result = service.submit(
            session_id=session_id,
            audio=data,
            ext=ext,
            duration_ms=duration_ms,
            utterance_id=utterance_id,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return StreamingResponse(sse(result["events"]), media_type="text/event-stream")


@router.post("/sessions/{session_id}/interrupt")
def interrupt(
    session_id: str, body: InterruptIn, service: ChatService = Depends(get_chat_service)
) -> dict:
    try:
        return service.mark_interrupted(session_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.patch("/turns/{turn_id}/transcript")
def edit_transcript(
    turn_id: str, body: TranscriptIn, service: ChatService = Depends(get_chat_service)
) -> dict:
    try:
        return service.edit_turn(turn_id, body.text)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/sessions/{session_id}/close")
def close(
    session_id: str,
    background: BackgroundTasks,
    service: ChatService = Depends(get_chat_service),
) -> dict:
    try:
        result = service.close(session_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    if result["reviewStatus"] == "pending":
        background.add_task(review_chat_task, session_id)
    return result


@router.get("/sessions/{session_id}/review")
def review(session_id: str, service: ChatService = Depends(get_chat_service)) -> dict:
    try:
        return service.review(session_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("/translate")
def translate(body: TranslateIn, service: ChatService = Depends(get_chat_service)) -> dict:
    try:
        return service.translate(body.text)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/sessions/{session_id}/hint")
def hint(session_id: str, service: ChatService = Depends(get_chat_service)) -> dict:
    try:
        return service.hint(session_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/sessions/{session_id}/nudge")
def nudge(session_id: str, service: ChatService = Depends(get_chat_service)) -> dict:
    try:
        return service.nudge(session_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("/sessions/{session_id}/confusion")
def confusion(session_id: str, service: ChatService = Depends(get_chat_service)) -> dict:
    try:
        return service.report_confusion(session_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("/sessions/{session_id}/retake")
def retake(
    session_id: str,
    audio: UploadFile = File(...),
    item_index: int = Form(alias="itemIndex"),
    duration_ms: int = Form(alias="durationMs"),
    service: ChatService = Depends(get_chat_service),
) -> dict:
    data = audio.file.read()
    ext = (audio.filename or "clip.webm").rsplit(".", 1)[-1].lower()
    try:
        return service.retake(
            session_id=session_id,
            item_index=item_index,
            audio=data,
            ext=ext,
            duration_ms=duration_ms,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
