import logging
import secrets
from datetime import datetime, timedelta

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import RedirectResponse
from pydantic import ValidationError
from pydantic_core import to_jsonable_python

from app import store
from app.graph import GRAPHS, run_stage
from app.i18n import get_locale
from app.llm import LLMError, LLMUnavailableError
from app.mailer import MailError
from app.schemas import InterviewRecord
from app.setup.closing import CloseError, answered_count, check_can_close
from app.setup.documents import MAX_UPLOAD_BYTES, DocumentError, read_document
from app.setup.editing import MAX_QUESTIONS, MIN_QUESTIONS, EditError, build_questions, check_can_edit
from app.setup.invitation import InvitationError, check_can_invite, send_invitation
from app.setup.listing import STATUSES, list_rows
from app.setup.team_settings import AutoInvite, load_auto_invite, save_auto_invite, should_auto_invite
from app.tunnel import public_base_url
from app.web import templates

log = logging.getLogger(__name__)
router = APIRouter(tags=["setup"])


def interview_link(record: InterviewRecord) -> str:
    return f"{public_base_url()}/interview/{record.token}"


@router.get("/setup")
def new_interview_form(request: Request):
    default_deadline = (datetime.now() + timedelta(days=7)).strftime("%Y-%m-%dT%H:%M")
    return templates.TemplateResponse(
        request, "setup/new_interview.html",
        {"form": {"voice": "female", "deadline": default_deadline, "language": get_locale(request)}},
    )


@router.post("/setup/interviews")
async def create_interview(
    request: Request,
    candidate_name: str = Form(...),
    candidate_email: str = Form(...),
    voice: str = Form("female"),
    language: str = Form("en"),
    deadline: str = Form(...),
    job_text: str = Form(""),
    cv_text: str = Form(""),
    job_file: UploadFile | None = File(None),
    cv_file: UploadFile | None = File(None),
):
    form = {
        "candidate_name": candidate_name, "candidate_email": candidate_email,
        "voice": voice, "language": language, "deadline": deadline,
        "job_text": job_text, "cv_text": cv_text,
    }

    def show_error(message: str, status: int = 400):
        return templates.TemplateResponse(
            request, "setup/new_interview.html",
            {"form": form, "error": message}, status_code=status,
        )

    try:
        job = await _text_or_file(job_text, job_file, "job description")
        cv = await _text_or_file(cv_text, cv_file, "CV")
        record = InterviewRecord(
            id=secrets.token_hex(3),
            candidate_name=candidate_name.strip(),
            candidate_email=candidate_email.strip(),
            voice=voice,
            language=language,
            deadline=deadline,
            job_text=job,
            cv_text=cv,
        )
    except DocumentError as e:
        return show_error(str(e))
    except ValidationError as e:
        return show_error(_readable(e))

    if "@" not in record.candidate_email:
        return show_error("Please enter a valid candidate email.")
    if record.deadline <= datetime.now():
        return show_error("The deadline must be in the future.")

    # generate the questions before saving, so a failed LLM call leaves nothing half-made
    try:
        result = GRAPHS["setup"].invoke(record)
        record = InterviewRecord.model_validate(
            {
                **record.model_dump(mode="json"),
                "questions": to_jsonable_python(result["questions"]),
                "cv_score": to_jsonable_python(result.get("cv_score")),
            }
        )
    except LLMUnavailableError as e:
        log.error("Question agent: LLM unavailable: %s", e)
        return show_error("The AI service is not available right now. Please try again in a minute.", 503)
    except (LLMError, ValidationError) as e:
        log.error("Question agent gave unusable questions: %s", e)
        return show_error("The AI returned questions we couldn't use. Please try again.", 502)

    store.create(record)
    log.info("Created interview %s with %d questions", record.id, len(record.questions))
    # redirect, so refreshing the page doesn't create a second interview
    url = f"/setup/interviews/{record.id}"
    if should_auto_invite(record.cv_score, load_auto_invite()):
        url += "?auto_sent=true" if _auto_invite(record) else "?auto_failed=true"
    return RedirectResponse(url, status_code=303)


@router.get("/setup/interviews")
def list_interviews(request: Request, status: str = "", q: str = ""):
    rows, counts = list_rows(store.list_all(), status=status, query=q)
    return templates.TemplateResponse(
        request, "setup/interviews.html",
        {"rows": rows, "counts": counts, "status": status if status in STATUSES else "",
         "q": q, "statuses": STATUSES},
    )


@router.get("/setup/interviews/{interview_id}")
def show_interview(request: Request, interview_id: str, sent: bool = False, saved: bool = False,
                   closed: bool = False, auto_sent: bool = False, auto_failed: bool = False):
    error = None
    if auto_failed:
        error = ("The CV score was high enough to send the invitation automatically, but the email "
                 "could not be sent. Check the mail settings and send it with the button.")
    return _interview_page(request, _get_or_404(interview_id), sent=sent, saved=saved, closed=closed,
                           auto_sent=auto_sent, error=error)


@router.post("/setup/interviews/{interview_id}/close")
def close_interview(request: Request, interview_id: str):
    record = _get_or_404(interview_id)
    try:
        check_can_close(record)
    except CloseError as e:
        return _interview_page(request, record, error=str(e), status_code=409)
    try:
        # the Interview stage's own graph: empty answers for the rest, status done
        run_stage("interview", record.id)
    except Exception:
        log.exception("Closing interview %s failed", record.id)
        return _interview_page(request, record, status_code=502,
                               error="The interview could not be closed. Please try again.")
    log.info("Interview %s closed by the recruiter", record.id)
    return RedirectResponse(f"/setup/interviews/{record.id}?closed=true", status_code=303)


@router.get("/setup/interviews/{interview_id}/edit")
def edit_questions_form(request: Request, interview_id: str):
    record = _get_or_404(interview_id)
    try:
        check_can_edit(record)
    except EditError as e:
        return _interview_page(request, record, error=str(e), status_code=409)
    rows = [{"skill": q.skill, "text": q.text, "key_points": "\n".join(q.key_points)} for q in record.questions]
    return _edit_page(request, record, rows)


@router.post("/setup/interviews/{interview_id}/questions")
async def save_questions(request: Request, interview_id: str):
    record = _get_or_404(interview_id)
    form = await request.form()
    skills, texts, points = form.getlist("skill"), form.getlist("text"), form.getlist("key_points")
    try:
        check_can_edit(record)
    except EditError as e:
        return _interview_page(request, record, error=str(e), status_code=409)
    try:
        questions = build_questions(skills, texts, points)
    except ValueError as e:
        message = str(e) if isinstance(e, EditError) else "The form was incomplete. Please try again."
        rows = [{"skill": s, "text": t, "key_points": p} for s, t, p in zip(skills, texts, points)]
        return _edit_page(request, record, rows, error=message, status_code=400)
    store.update_fields(record.id, {"questions": questions})
    log.info("Questions edited for interview %s (%d questions)", record.id, len(questions))
    return RedirectResponse(f"/setup/interviews/{record.id}?saved=true", status_code=303)


@router.post("/setup/interviews/{interview_id}/invite")
def invite_candidate(request: Request, interview_id: str):
    record = _get_or_404(interview_id)
    try:
        send_invitation(record, interview_link(record))
    except InvitationError as e:
        return _interview_page(request, record, error=str(e), status_code=409)
    except MailError as e:
        log.error("Invitation for %s not sent: %s", record.id, e)
        return _interview_page(
            request, record, status_code=503,
            error="The email could not be sent. Check the mail settings and try again.",
        )
    store.update_fields(record.id, {"invitation_sent": "manual"})
    log.info("Invitation sent for interview %s", record.id)
    return RedirectResponse(f"/setup/interviews/{record.id}?sent=true", status_code=303)


@router.get("/setup/settings")
def settings_form(request: Request, saved: bool = False):
    return _settings_page(request, load_auto_invite(), saved=saved)


@router.post("/setup/settings")
def save_settings(request: Request, auto_invite: str = Form(""), min_score: str = Form("")):
    try:
        rule = AutoInvite(enabled=auto_invite == "on", min_score=min_score)
    except ValidationError:
        return _settings_page(
            request, load_auto_invite(), status_code=400,
            error="The minimum CV score must be a whole number from 0 to 100.",
        )
    save_auto_invite(rule)
    log.info("Auto-invite set to %s, minimum CV score %d", "on" if rule.enabled else "off", rule.min_score)
    return RedirectResponse("/setup/settings?saved=true", status_code=303)


def _auto_invite(record: InterviewRecord) -> bool:
    """Send the invitation from the auto-invite rule. Returns False if it couldn't be sent."""
    try:
        send_invitation(record, interview_link(record))
    except (InvitationError, MailError) as e:
        log.error("Automatic invitation for %s not sent: %s", record.id, e)
        return False
    store.update_fields(record.id, {"invitation_sent": "auto"})
    log.info("Invitation sent automatically for interview %s (CV score %d)", record.id, record.cv_score.score)
    return True


def _settings_page(request: Request, rule: AutoInvite, saved=False, error=None, status_code=200):
    return templates.TemplateResponse(
        request, "setup/settings.html",
        {"rule": rule, "saved": saved, "error": error}, status_code=status_code,
    )


def _get_or_404(interview_id: str) -> InterviewRecord:
    record = store.get(interview_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Interview not found")
    return record


def _interview_page(request: Request, record: InterviewRecord, sent=False, saved=False, closed=False,
                    auto_sent=False, error=None, status_code=200):
    try:
        check_can_invite(record)
        can_invite = True
    except InvitationError:
        can_invite = False
    try:
        check_can_close(record)
        can_close = True
    except CloseError:
        can_close = False
    return templates.TemplateResponse(
        request, "setup/interview_created.html",
        {"record": record, "link": interview_link(record), "sent": sent, "saved": saved,
         "error": error, "can_invite": can_invite, "can_edit": record.status == "invited",
         "closed": closed, "can_close": can_close, "answered": answered_count(record),
         "auto_sent": auto_sent, "rule": load_auto_invite()},
        status_code=status_code,
    )


def _edit_page(request: Request, record: InterviewRecord, rows: list[dict], error=None, status_code=200):
    return templates.TemplateResponse(
        request, "setup/edit_questions.html",
        {"record": record, "rows": rows, "error": error,
         "min_questions": MIN_QUESTIONS, "max_questions": MAX_QUESTIONS},
        status_code=status_code,
    )


async def _text_or_file(text: str, upload: UploadFile | None, label: str) -> str:
    # browsers send an empty file field when nothing was chosen
    if upload is not None and upload.filename:
        # read one byte past the limit: enough to know it's too big, without loading it all
        return read_document(upload.filename, await upload.read(MAX_UPLOAD_BYTES + 1))
    if text.strip():
        return text.strip()
    raise DocumentError(f"Please paste the {label} or upload it as a PDF or TXT file.")


def _readable(error: ValidationError) -> str:
    first = error.errors()[0]
    field = first["loc"][0] if first["loc"] else "input"
    return f"Please check the {field}: {first['msg']}."
