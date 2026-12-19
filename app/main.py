"""Run with: uvicorn app.main:app --reload"""

import logging
import sqlite3
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.i18n import LANGUAGE_COOKIE, SUPPORTED_LANGUAGES
from app.interview.routes import router as interview_router
from app.llm import LLMError, LLMUnavailableError
from app.review.routes import router as review_router
from app.setup.routes import router as setup_router
from app.tunnel import allowed_through_tunnel, came_through_tunnel, has_team_password

logging.basicConfig(
    level=settings.log_level,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger(__name__)

app = FastAPI(title="AI Voice Interviewer")


@app.middleware("http")
async def recruiter_pages_need_the_team_password(request: Request, call_next):
    # through the tunnel the candidate's parts are open; recruiter pages need TEAM_PASSWORD,
    # and without one set they don't work from outside at all
    if came_through_tunnel(request.headers) and not allowed_through_tunnel(request.url.path):
        if not settings.team_password:
            return JSONResponse(status_code=403, content={"detail": "Not available from outside."})
        if not has_team_password(request.headers):
            log.warning("Wrong or missing team password for %s", request.url.path)
            # this header makes the browser show its own password box
            return PlainTextResponse(
                "The team password is needed for this page.",
                status_code=401,
                headers={"WWW-Authenticate": 'Basic realm="AI Interviewer team", charset="UTF-8"'},
            )
    return await call_next(request)


app.include_router(setup_router)
app.include_router(interview_router)
app.include_router(review_router)

Path(settings.media_dir).mkdir(parents=True, exist_ok=True)
STATIC_DIR = Path(__file__).parent.parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
app.mount("/media", StaticFiles(directory=settings.media_dir), name="media")


@app.get("/health")
def health():
    try:
        Path(settings.db_path).parent.mkdir(parents=True, exist_ok=True)
        sqlite3.connect(settings.db_path).close()
    except sqlite3.Error:
        log.exception("Health check: database not reachable")
        return JSONResponse(status_code=503, content={"status": "error", "database": "down"})
    return {"status": "ok", "llm_provider": settings.llm_provider}


@app.post("/language")
def set_language(language: str = Form(...), next: str = Form("/setup")):
    if language not in SUPPORTED_LANGUAGES:
        raise HTTPException(status_code=400, detail="Unsupported language")
    target = urlsplit(next)
    if (
        not next.startswith("/")
        or next.startswith("//")
        or target.netloc
        or "\\" in next
        or any(ord(char) < 32 for char in next)
    ):
        raise HTTPException(status_code=400, detail="Invalid redirect target")
    response = RedirectResponse(next, status_code=303)
    response.set_cookie(
        LANGUAGE_COOKIE,
        language,
        max_age=60 * 60 * 24 * 365,
        httponly=True, samesite="lax",
    )
    return response


@app.exception_handler(LLMUnavailableError)
def llm_unavailable(request: Request, exc: LLMUnavailableError):
    log.error("LLM unavailable: %s", exc)
    return JSONResponse(
        status_code=503,
        content={"detail": f"The AI service is not available right now. {exc}"},
    )


@app.exception_handler(LLMError)
def llm_bad_reply(request: Request, exc: LLMError):
    log.error("LLM gave an unusable reply: %s", exc)
    return JSONResponse(
        status_code=502,
        content={"detail": "The AI service gave an unusable answer. Please try again."},
    )
