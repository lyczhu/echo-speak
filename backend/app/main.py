import logging
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import Scope

from app.adapters.errors import ProviderError
from app.routes.chat import router as chat_router
from app.routes.drill import router as drill_router
from app.routes.review import router as review_router
from app.settings import settings

log = logging.getLogger("echo.provider")

app = FastAPI(title="echo-speak")
app.include_router(drill_router)
app.include_router(review_router)
app.include_router(chat_router)

# Vite writes the SPA build to frontend/dist, which lives two levels above app/main.py.
# Serving it here keeps production to a single uvicorn process.
DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"


class SPAStaticFiles(StaticFiles):
    """Serve index.html for client-side routes while keeping real 404s.

    An unknown API path must stay a 404 so routing mistakes do not turn into a silent
    HTML 200, and a missing file with an extension must stay a 404 so a broken asset
    does not come back as HTML with the wrong content type.
    """

    async def get_response(self, path: str, scope: Scope) -> Response:
        # StaticFiles signals a miss by raising, not by returning a 404 response.
        try:
            response = await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            if exc.status_code != 404:
                raise
            response = Response(status_code=404)
        if response.status_code != 404:
            return response
        # StaticFiles hands the path over without a leading slash and with OS separators.
        route = path.replace("\\", "/")
        if route.startswith("api/") or "." in route.rsplit("/", 1)[-1]:
            return response
        return await super().get_response("index.html", scope)


@app.get("/api/health")
def health() -> dict[str, bool]:
    return {"ok": True}


# A transcript the provider could not produce is not the learner's fault, and the stack trace of
# a provider outage is not something the app can show either.
@app.exception_handler(ProviderError)
def provider_failure(_request: Request, exc: ProviderError) -> JSONResponse:
    # The response stays generic; the server log keeps which provider and why, because a 503 with
    # no detail is otherwise impossible to diagnose after the fact.
    log.warning("provider failure provider=%s code=%s %s", exc.provider, exc.code, exc)
    return JSONResponse(status_code=503, content={"detail": "语音服务暂时不可用，请稍后再试"})


# StaticFiles refuses to mount a directory that does not exist yet, so the audio folder has to
# be created before the app is imported on a fresh checkout.
AUDIO_DIR = settings.data_dir / "audio"
AUDIO_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/api/audio", StaticFiles(directory=AUDIO_DIR), name="audio")


if DIST.is_dir():
    app.mount("/", SPAStaticFiles(directory=DIST, html=True), name="web")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=settings.port, reload=True)
