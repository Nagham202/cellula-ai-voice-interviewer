"""Run with: uvicorn app.main:app --reload"""

import logging
import sqlite3
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.interview.routes import router as interview_router
from app.llm import LLMError, LLMUnavailableError
from app.review.routes import router as review_router
from app.setup.routes import router as setup_router

logging.basicConfig(
    level=settings.log_level,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger(__name__)

app = FastAPI(title="AI Voice Interviewer")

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
