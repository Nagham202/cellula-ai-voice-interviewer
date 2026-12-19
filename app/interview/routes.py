"""The interview stage's web routes: the candidate's page, then start, turn and end.

Plain requests only, no Server-Sent Events: the Cloudflare tunnel doesn't stream them.

Before each request we join the shared record and our own session into one dict
for interviewer.py, and after it we split the dict again to save it."""
import logging
import secrets
import time
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Form, HTTPException, Request, UploadFile
from langsmith import trace

from app import graph, store
from app.config import settings
from app.web import templates
from app.interview.classifier import classify
from app.interview.interviewer import current_question, end_early, reply, start
from app.interview.session_store import load_session, save_session
from app.interview.stt import transcribe
from app.interview.tts import speak

router = APIRouter(prefix="/interview", tags=["interview"])
logger = logging.getLogger(__name__)

# The only fields of the shared record this stage may change (OWNED_FIELDS in app/graph.py)
SHARED_FIELDS = ("questions", "answers", "status")

# Said right after the candidate presses Done, while the server works on the answer
FILLER = "One moment."


def load_interview(token):
    """Join the shared record and our session into one dict, or stop with 404 if the link is wrong."""
    record = store.get_by_token(token)
    if record is None:
        raise HTTPException(status_code=404, detail="Interview not found")
    interview = record.model_dump(mode="json")
    session = load_session(record.id)
    if session is not None:
        interview.update(session)
    return interview


def save_interview(interview):
    """Split the dict again. The shared fields go to the team's record, only the ones
    that changed, like graph.py does. The conversation and progress go to our own table."""
    saved = store.get(interview["id"]).model_dump(mode="json")
    changes = {}
    for field in SHARED_FIELDS:
        if interview[field] != saved[field]:
            changes[field] = interview[field]
    if changes:
        store.update_fields(interview["id"], changes)
    save_session(interview["id"], {"conversation": interview["conversation"],
                                   "progress": interview["progress"]})


def finish_interview(interview_id):
    """Run the interview graph, so the record is complete for the Review stage.
    It runs after the last reply was sent, so the candidate never waits for it."""
    try:
        graph.run_stage("interview", interview_id)
    except Exception:
        logger.exception("The interview graph failed for interview %s", interview_id)


def link_expired(interview):
    """True when the interview's deadline has passed."""
    return datetime.fromisoformat(interview["deadline"]) <= datetime.now()


def last_words(interview):
    """What the interviewer said last, to say it again after a page refresh."""
    for turn in reversed(interview["conversation"]):
        if turn["role"] == "interviewer":
            return turn["text"]


def spoken(interview, text):
    """Turn the interviewer's words into audio, and tell the page where we are."""
    p = interview["progress"]
    return {
        "audio_url": "/" + speak(text, interview["voice"], interview["language"]),
        "number": min(p["index"] + 1, len(interview["questions"])),
        "total": len(interview["questions"]),
        "done": interview["status"] == "done",
    }


def save_recording(interview, file):
    """Save what the candidate recorded, one file for each time they speak.
    Returns where the file is on disk, and its web address for the record."""
    # The random part makes the address impossible to guess,
    # because anyone who knows an address under /media can open it.
    name = f"{interview['id']}_t{len(interview['conversation'])}_{secrets.token_hex(8)}"
    suffix = Path(file.filename or "").suffix or ".webm"
    path = Path(settings.media_dir) / "answers" / (name + suffix)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        f.write(file.file.read())
    return path, f"media/answers/{name}{suffix}"


@router.get("/{token}")
def interview_page(request: Request, token: str):
    """The candidate's page. The page reads the token from its own address."""
    record = store.get_by_token(token)
    if record is None:
        return templates.TemplateResponse(request, "interview.html", {"record": None})
    request.state.locale_override = record.language
    return templates.TemplateResponse(request, "interview.html", {"record": record})


@router.post("/{token}/start")
def start_interview(token: str):
    interview = load_interview(token)
    if interview["status"] == "invited":
        if link_expired(interview):
            raise HTTPException(status_code=409, detail="The interview link has expired")
        text = start(interview)
    elif interview["status"] == "in_progress":
        # The page was opened again: say the last thing again, do not start over
        text = last_words(interview)
    else:
        raise HTTPException(status_code=409, detail="The interview is already finished")
    save_interview(interview)
    response = spoken(interview, text)
    filler = "لحظة من فضلك." if interview["language"] == "ar" else FILLER
    response["filler_url"] = "/" + speak(filler, interview["voice"], interview["language"])
    return response


@router.post("/{token}/turn")
def take_turn(token: str, file: UploadFile, background_tasks: BackgroundTasks,
              answer_id: str = Form(""), camera_covered: float = Form(0.0)):
    interview = load_interview(token)

    # The page sends an answer again when the internet cut before our reply arrived.
    # If we already took this answer, say the same reply again. Never take it twice.
    progress = interview.get("progress") or {}
    if answer_id and progress.get("last_answer_id") == answer_id:
        return spoken(interview, last_words(interview))

    if interview["status"] != "in_progress":
        raise HTTPException(status_code=409, detail="The interview is not running")

    path, media = save_recording(interview, file)

    # When LangSmith tracing is on, the whole turn is one trace, with every step inside it
    with trace("interview_turn", inputs={"interview_id": interview["id"]}) as run:
        # Time each step, to see where the waiting comes from
        question = current_question(interview)
        begin = time.perf_counter()
        said = transcribe(path, question, interview["language"])
        heard_at = time.perf_counter()
        kind = classify(said, question, interview["language"])
        sorted_at = time.perf_counter()
        text = reply(interview, said, kind, media, camera_covered)
        interview["progress"]["last_answer_id"] = answer_id
        save_interview(interview)
        replied_at = time.perf_counter()
        response = spoken(interview, text)
        spoken_at = time.perf_counter()
        run.end(outputs={"said": said, "kind": kind, "reply": text})
    logger.info(
        "Turn: speech to text %.1fs, classify %.1fs, reply %.1fs, text to speech %.1fs, total %.1fs",
        heard_at - begin, sorted_at - heard_at, replied_at - sorted_at, spoken_at - replied_at, spoken_at - begin,
    )
    if interview["status"] == "done":
        background_tasks.add_task(finish_interview, interview["id"])
    return response


@router.post("/{token}/end")
def end_interview(token: str, background_tasks: BackgroundTasks):
    interview = load_interview(token)
    if interview["status"] == "in_progress":
        end_early(interview)
        save_interview(interview)
        background_tasks.add_task(finish_interview, interview["id"])
    return {"done": True}