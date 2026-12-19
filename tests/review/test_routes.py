from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app import store
from app.main import app
from app.llm import LLMUnavailableError
from app.mailer import MailError
from app.schemas import Answer, Email, InterviewRecord, Question, Report, Score
import app.review.routes as review_routes


def make_record(**changes) -> InterviewRecord:
    record = InterviewRecord(
        id="review-route",
        candidate_name="Sara Example",
        candidate_email="sara@example.com",
        deadline=datetime.now() + timedelta(days=3),
        job_text="Junior Python Developer",
        cv_text="Built FastAPI applications.",
        status="done",
        questions=[
            Question(
                id=1,
                text="How do you test an API?",
                skill="Testing",
                key_points=["pytest", "fakes", "failure cases"],
            )
        ],
        answers=[
            Answer(question_id=1, text="I use pytest and fake dependencies.")
        ],
        scores=[
            Score(
                question_id=1,
                score=4,
                reason="Covers testing, fakes, and success cases.",
            )
        ],
        report=Report(
            strengths=["Strong testing habits"],
            weak_points=["Could add more failure examples"],
            suggestion="next round",
        ),
        email=Email(
            subject="Interview next steps",
            body="Dear Sara,\n\nThank you for completing the interview.",
            status="draft",
        ),
    )
    return record.model_copy(update=changes)


@pytest.fixture
def client():
    return TestClient(app)


def saved_record(**changes):
    record = make_record(**changes)
    store.create(record)
    return record


def test_review_page_and_pdf(client):
    record = saved_record()

    page = client.get(f"/setup/interviews/{record.id}/review")
    assert page.status_code == 200
    assert "Sara Example" in page.text
    assert "Interview next steps" in page.text

    pdf = client.get(f"/setup/interviews/{record.id}/review/pdf")
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF")
    assert "attachment" in pdf.headers["content-disposition"]


def test_pdf_requires_generated_review(client):
    record = saved_record(scores=[], report=None)

    response = client.get(f"/setup/interviews/{record.id}/review/pdf")

    assert response.status_code == 409


def test_arabic_review_pdf_is_generated(client):
    record = saved_record(language="ar")
    response = client.get(f"/setup/interviews/{record.id}/review/pdf")
    assert response.status_code == 200
    assert response.content.startswith(b"%PDF")


def test_review_generate_runs_real_graph_with_fake_llm(client):
    record = make_record(status="done")
    record = record.model_copy(update={"scores": [], "report": None, "email": None})
    store.create(record)

    response = client.post(
        f"/setup/interviews/{record.id}/review/generate",
        follow_redirects=False,
    )

    assert response.status_code == 303
    saved = store.get(record.id)
    assert len(saved.scores) == 1
    assert saved.report is not None
    assert saved.email is not None
    assert saved.email.status == "draft"


def test_review_is_blocked_before_interview_is_done(client):
    record = saved_record(status="in_progress")

    response = client.get(f"/setup/interviews/{record.id}/review")

    assert response.status_code == 409


def test_report_can_be_edited(client):
    record = saved_record()

    response = client.post(
        f"/setup/interviews/{record.id}/review/report",
        data={
            "strengths": "Clear API testing\nUses pytest",
            "weak_points": "Few failure examples",
            "suggestion": "next round",
        },
        follow_redirects=False,
    )

    assert response.status_code == 303
    saved = store.get(record.id)
    assert saved.report.strengths == ["Clear API testing", "Uses pytest"]
    assert saved.report.weak_points == ["Few failure examples"]


def test_report_edit_rejects_no_strengths(client):
    record = saved_record()

    response = client.post(
        f"/setup/interviews/{record.id}/review/report",
        data={
            "strengths": "   ",
            "weak_points": "Some weak point",
            "suggestion": "reject",
        },
    )

    assert response.status_code == 400


def test_email_can_be_edited_but_is_reset_to_draft(client):
    record = saved_record(
        email=Email(
            subject="Old subject",
            body="Old body",
            status="approved",
        )
    )

    response = client.post(
        f"/setup/interviews/{record.id}/review/email",
        data={
            "subject": "Next interview",
            "body": "Dear Sara,\n\nPlease join the next round.",
        },
        follow_redirects=False,
    )

    assert response.status_code == 303
    saved = store.get(record.id)
    assert saved.email.status == "draft"
    assert saved.email.subject == "Next interview"


@pytest.mark.parametrize(
    "subject,body",
    [
        ("", "Valid body"),
        ("Valid subject", ""),
    ],
)
def test_email_edit_requires_subject_and_body(client, subject, body):
    record = saved_record()

    response = client.post(
        f"/setup/interviews/{record.id}/review/email",
        data={"subject": subject, "body": body},
    )

    assert response.status_code == 400


def test_email_cannot_be_sent_as_draft(client):
    record = saved_record()

    response = client.post(f"/setup/interviews/{record.id}/review/send")

    assert response.status_code == 409


def test_email_must_be_approved_before_sending(client, monkeypatch):
    record = saved_record()
    monkeypatch.setattr(review_routes, "send_email", lambda *args, **kwargs: None)

    approval = client.post(
        f"/setup/interviews/{record.id}/review/approve",
        follow_redirects=False,
    )
    assert approval.status_code == 303

    approved = store.get(record.id)
    assert approved.email.status == "approved"

    sending = client.post(
        f"/setup/interviews/{record.id}/review/send",
        follow_redirects=False,
    )
    assert sending.status_code == 303

    sent = store.get(record.id)
    assert sent.email.status == "sent"
    assert sent.status == "sent"


def test_smtp_failure_keeps_email_approved(client, monkeypatch):
    record = saved_record(
        email=Email(
            subject="Interview next steps",
            body="Dear Sara",
            status="approved",
        )
    )

    def fail_send(*args, **kwargs):
        raise MailError("mail server unavailable")

    monkeypatch.setattr(review_routes, "send_email", fail_send)

    response = client.post(f"/setup/interviews/{record.id}/review/send")

    assert response.status_code == 503
    unchanged = store.get(record.id)
    assert unchanged.email.status == "approved"
    assert unchanged.status == "done"


def test_sent_email_cannot_be_edited_or_approved(client):
    record = saved_record(
        email=Email(
            subject="Already sent",
            body="Dear Sara",
            status="sent",
        )
    )

    edit = client.post(
        f"/setup/interviews/{record.id}/review/email",
        data={"subject": "Changed", "body": "Changed"},
    )
    approve = client.post(f"/setup/interviews/{record.id}/review/approve")
    send = client.post(f"/setup/interviews/{record.id}/review/send")

    assert edit.status_code == 409
    assert approve.status_code == 409
    assert send.status_code == 409


def test_review_cannot_be_regenerated_after_the_email_is_sent(client, monkeypatch):
    sent = []
    monkeypatch.setattr(review_routes, "send_email", lambda *args, **kwargs: sent.append(args))
    record = saved_record()
    page = f"/setup/interviews/{record.id}/review"
    client.post(page + "/approve")
    client.post(page + "/send")

    again = client.post(page + "/generate", follow_redirects=False)

    assert again.status_code == 409
    assert store.get(record.id).email.status == "sent"
    assert len(sent) == 1
    assert "Regenerate review" not in client.get(page).text


def test_busy_ai_shows_a_message_on_the_review_page(client, monkeypatch):
    record = saved_record()

    def busy(*args, **kwargs):
        raise LLMUnavailableError("Groq rate limit reached")

    monkeypatch.setattr(review_routes.graph, "run_stage", busy)
    reply = client.post(f"/setup/interviews/{record.id}/review/generate")

    assert reply.status_code == 200
    assert "The AI service is busy" in reply.text
