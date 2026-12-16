import logging
from io import BytesIO
from html import escape
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from app import graph, store
from app.llm import LLMUnavailableError
from app.mailer import MailError, send_email
from app.schemas import Email, InterviewRecord, Report

log = logging.getLogger(__name__)
router = APIRouter(prefix="/setup/interviews", tags=["review"])
templates = Jinja2Templates(directory=Path(__file__).parent.parent.parent / "templates")


def _get_or_404(interview_id: str) -> InterviewRecord:
    record = store.get(interview_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Interview not found")
    return record


def _back_with_error(interview_id: str, message: str) -> RedirectResponse:
    return RedirectResponse(
        f"/setup/interviews/{interview_id}/review?error={quote(message)}",
        status_code=303,
    )


def _require_done(record: InterviewRecord) -> None:
    if record.status not in ("done", "sent"):
        raise HTTPException(status_code=409, detail="The interview is not ready for review")


@router.get("/{interview_id}/review")
def review_page(request: Request, interview_id: str, generated: bool = False,
                saved: bool = False, approved: bool = False, sent: bool = False,
                error: str = ""):
    record = _get_or_404(interview_id)
    try:
        _require_done(record)
    except HTTPException as exc:
        return templates.TemplateResponse(
            request,
            "review/review.html",
            {"record": record, "error": exc.detail, "generated": False,
             "saved": False, "approved": False, "sent": False},
            status_code=exc.status_code,
        )
    return templates.TemplateResponse(
        request,
        "review/review.html",
        {"record": record, "error": error, "generated": generated,
         "saved": saved, "approved": approved, "sent": sent},
    )


@router.post("/{interview_id}/review/generate")
def generate_review(interview_id: str):
    record = _get_or_404(interview_id)
    _require_done(record)
    # a new review would make a new draft, and the candidate could be emailed twice
    if record.email is not None and record.email.status == "sent":
        raise HTTPException(status_code=409, detail="The email has already been sent")
    try:
        graph.run_stage("review", interview_id)
    except LLMUnavailableError:
        log.warning("AI service busy while generating the review for interview %s", interview_id)
        return _back_with_error(interview_id, "The AI service is busy. Wait a minute and try again.")
    except Exception:
        log.exception("Review generation failed for interview %s", interview_id)
        return _back_with_error(interview_id, "The review could not be generated. Please try again.")
    return RedirectResponse(
        f"/setup/interviews/{interview_id}/review?generated=true",
        status_code=303,
    )


@router.post("/{interview_id}/review/report")
async def edit_report(request: Request, interview_id: str,
                      strengths: str = Form(...),
                      weak_points: str = Form(...),
                      suggestion: str = Form(...)):
    record = _get_or_404(interview_id)
    _require_done(record)
    if record.report is None:
        raise HTTPException(status_code=409, detail="Generate the report first")
    if record.email is not None and record.email.status == "sent":
        raise HTTPException(status_code=409, detail="A sent email cannot be changed")
    if suggestion not in ("next round", "reject"):
        raise HTTPException(status_code=400, detail="Choose a valid recommendation")

    strength_items = [item.strip() for item in strengths.splitlines() if item.strip()]
    weak_items = [item.strip() for item in weak_points.splitlines() if item.strip()]
    if not strength_items:
        raise HTTPException(status_code=400, detail="Add at least one strength")

    report = Report(
        strengths=strength_items,
        weak_points=weak_items,
        suggestion=suggestion,
    )
    store.update_fields(record.id, {"report": report})
    return RedirectResponse(
        f"/setup/interviews/{interview_id}/review?saved=true",
        status_code=303,
    )


@router.post("/{interview_id}/review/email")
async def edit_email(request: Request, interview_id: str,
                     subject: str | None = Form(None),
                     body: str | None = Form(None)):
    record = _get_or_404(interview_id)
    _require_done(record)
    if record.email is None:
        raise HTTPException(status_code=409, detail="Generate the email first")
    if record.email.status == "sent":
        raise HTTPException(status_code=409, detail="A sent email cannot be edited")
    if subject is None or not subject.strip():
        return templates.TemplateResponse(
            request,
            "review/review.html",
            {"record": record, "error": "The email subject is required.",
             "generated": False, "saved": False, "approved": False, "sent": False},
            status_code=400,
        )
    if body is None or not body.strip():
        return templates.TemplateResponse(
            request,
            "review/review.html",
            {"record": record, "error": "The email body is required.",
             "generated": False, "saved": False, "approved": False, "sent": False},
            status_code=400,
        )

    edited = Email(subject=subject.strip(), body=body.strip(), status="draft")
    store.update_fields(record.id, {"email": edited})
    return RedirectResponse(
        f"/setup/interviews/{interview_id}/review?saved=true",
        status_code=303,
    )


@router.post("/{interview_id}/review/approve")
def approve_email(interview_id: str):
    record = _get_or_404(interview_id)
    _require_done(record)
    if record.email is None:
        raise HTTPException(status_code=409, detail="Generate the email first")
    if record.email.status == "sent":
        raise HTTPException(status_code=409, detail="The email has already been sent")
    if not record.email.subject.strip() or not record.email.body.strip():
        raise HTTPException(status_code=400, detail="A subject and body are required")

    approved = record.email.model_copy(update={"status": "approved"})
    store.update_fields(record.id, {"email": approved})
    return RedirectResponse(
        f"/setup/interviews/{interview_id}/review?approved=true",
        status_code=303,
    )


@router.post("/{interview_id}/review/send")
def send_approved_email(interview_id: str):
    record = _get_or_404(interview_id)
    _require_done(record)
    if record.email is None:
        raise HTTPException(status_code=409, detail="Generate the email first")
    if record.email.status != "approved":
        raise HTTPException(status_code=409, detail="The email must be approved before it is sent")
    if record.email.status == "sent":
        raise HTTPException(status_code=409, detail="The email has already been sent")
    if not record.email.subject.strip() or not record.email.body.strip():
        raise HTTPException(status_code=400, detail="A subject and body are required")
    if "@" not in record.candidate_email:
        raise HTTPException(status_code=400, detail="The candidate email address is invalid")

    try:
        send_email(
            record.candidate_email,
            record.email.subject,
            record.email.body,
        )
    except MailError as exc:
        log.error("Feedback email for %s not sent: %s", record.id, exc)
        raise HTTPException(status_code=503, detail="The email could not be sent. Please try again.") from exc

    sent_email = record.email.model_copy(update={"status": "sent"})
    store.update_fields(record.id, {"email": sent_email, "status": "sent"})
    return RedirectResponse(
        f"/setup/interviews/{interview_id}/review?sent=true",
        status_code=303,
    )


@router.get("/{interview_id}/review/pdf")
def review_pdf(interview_id: str):
    record = _get_or_404(interview_id)
    _require_done(record)
    if record.report is None and not record.scores:
        raise HTTPException(status_code=409, detail="Generate the review first")

    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=2 * cm,
        leftMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
    )
    styles = getSampleStyleSheet()
    styles["Heading1"].alignment = TA_LEFT
    story = [
        Paragraph("AI Interview Review", styles["Title"]),
        Spacer(1, 0.4 * cm),
        Paragraph(f"<b>Candidate:</b> {escape(record.candidate_name)}", styles["Normal"]),
        Paragraph(f"<b>Interview:</b> {escape(record.id)}", styles["Normal"]),
        Spacer(1, 0.5 * cm),
        Paragraph("Scores", styles["Heading2"]),
    ]

    questions = {question.id: question for question in record.questions}
    if record.scores:
        for score in record.scores:
            question = questions.get(score.question_id)
            question_text = question.text if question else "Unknown question"
            story.append(Paragraph(
                f"<b>Question {score.question_id} - {score.score}/5</b>",
                styles["Heading3"],
            ))
            story.append(Paragraph(escape(question_text), styles["Normal"]))
            story.append(Paragraph(escape(score.reason), styles["Normal"]))
            story.append(Spacer(1, 0.25 * cm))
    else:
        story.append(Paragraph("No scores available.", styles["Normal"]))

    if record.report:
        story.append(Paragraph("Report", styles["Heading2"]))
        story.append(Paragraph("<b>Strengths</b>", styles["Heading3"]))
        for strength in record.report.strengths:
            story.append(Paragraph(escape(strength), styles["Normal"]))
        story.append(Paragraph("<b>Weak points</b>", styles["Heading3"]))
        for weak_point in record.report.weak_points:
            story.append(Paragraph(escape(weak_point), styles["Normal"]))
        story.append(Paragraph(
            f"<b>Recommendation:</b> {record.report.suggestion}",
            styles["Normal"],
        ))

    document.build(story)
    pdf = buffer.getvalue()
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f'attachment; filename="interview-{record.id}-review.pdf"'
            )
        },
    )
