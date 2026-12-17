from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from app.deps import get_review_service
from app.services.review_service import ReviewService

router = APIRouter(prefix="/api")


@router.get("/review/next")
def next_chunk(service: ReviewService = Depends(get_review_service)) -> dict:
    return service.next_chunk()


@router.post("/review/turns")
async def submit_turn(
    audio: UploadFile = File(...),
    chunk_id: str = Form(alias="chunkId"),
    duration_ms: int = Form(alias="durationMs"),
    service: ReviewService = Depends(get_review_service),
) -> dict:
    data = await audio.read()
    ext = (audio.filename or "clip.webm").rsplit(".", 1)[-1].lower()
    try:
        return service.submit_turn(chunk_id=chunk_id, audio=data, ext=ext, duration_ms=duration_ms)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
