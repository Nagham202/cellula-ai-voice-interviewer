"""Invitation email: sending, refusing, and what the candidate's link does afterwards.
smtplib.SMTP is replaced with a fake, so no email is really sent."""

import smtplib
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app import mailer, store
from app.config import settings
from app.main import app
from app.schemas import InterviewRecord
from app.setup.invitation import invitation_text
from tests.setup.test_samples import load


class FakeSMTP:
    """Stands in for smtplib.SMTP and keeps every message 'sent' through it."""

    sent = []
    fail_with = None

    def __init__(self, host, port, local_hostname=None, timeout=None):
        self.host, self.port = host, port
        self.tls = self.login_as = None

    def __enter__(self):
        if FakeSMTP.fail_with:
            raise FakeSMTP.fail_with
        return self

    def __exit__(self, *args):
        return False

    def starttls(self):
        self.tls = True

    def login(self, user, password):
        self.login_as = user

    def send_message(self, message):
        FakeSMTP.sent.append({"message": message, "smtp": self})


@pytest.fixture(autouse=True)
def fake_smtp(monkeypatch):
    FakeSMTP.sent, FakeSMTP.fail_with = [], None
    monkeypatch.setattr(mailer.smtplib, "SMTP", FakeSMTP)
    return FakeSMTP


@pytest.fixture
def client():
    return TestClient(app)


def saved_interview(**changes) -> InterviewRecord:
    record = InterviewRecord.model_validate(load("setup"))
    record = record.model_copy(update={"deadline": datetime.now() + timedelta(days=3), **changes})
    store.create(record)
    return record


# --- the email itself ---

def test_send_email_uses_settings(monkeypatch):
    monkeypatch.setattr(settings, "smtp_from", "hr@example.com")
    mailer.send_email("sara@example.com", "Hello", "Body text")

    sent = FakeSMTP.sent[0]
    assert (sent["smtp"].host, sent["smtp"].port) == (settings.smtp_host, settings.smtp_port)
    assert sent["message"]["From"] == "hr@example.com"
    assert sent["message"]["To"] == "sara@example.com"
    assert sent["message"]["Subject"] == "Hello"
    assert sent["smtp"].tls is None  # local test server: no TLS, no login


def test_real_server_uses_tls_and_login(monkeypatch):
    monkeypatch.setattr(settings, "smtp_user", "me@example.com")
    monkeypatch.setattr(settings, "smtp_password", "app-password")
    mailer.send_email("sara@example.com", "Hello", "Body")

    smtp = FakeSMTP.sent[0]["smtp"]
    assert smtp.tls is True
    assert smtp.login_as == "me@example.com"


@pytest.mark.parametrize("error, message", [
    (ConnectionRefusedError("refused"), "Can't send"),
    (smtplib.SMTPAuthenticationError(535, b"bad login"), "rejected the login"),
])
def test_mail_problems_become_mail_error(error, message):
    FakeSMTP.fail_with = error
    with pytest.raises(mailer.MailError, match=message):
        mailer.send_email("sara@example.com", "Hello", "Body")


def test_invitation_text_has_name_link_deadline_and_job():
    record = InterviewRecord.model_validate(load("setup"))
    record = record.model_copy(update={"deadline": datetime(2030, 3, 15, 17, 0)})
    text = invitation_text(record, "http://example.com/interview/abc")

    assert record.candidate_name in text
    assert "http://example.com/interview/abc" in text
    assert "Friday 15 March 2030, 17:00" in text
    assert record.job_text.splitlines()[0].strip() in text
    assert "a few questions" in text  # no number, so editing the questions never makes it wrong


# --- the recruiter page ---

def test_page_shows_send_button(client):
    record = saved_interview()
    page = client.get(f"/setup/interviews/{record.id}")
    assert "Send invitation" in page.text


def test_send_invitation_emails_the_link(client, monkeypatch):
    monkeypatch.setattr(settings, "public_base_url", "https://interviews.example.com/")
    record = saved_interview()

    response = client.post(f"/setup/interviews/{record.id}/invite", follow_redirects=False)
    assert response.status_code == 303

    message = FakeSMTP.sent[0]["message"]
    assert message["To"] == record.candidate_email
    assert f"https://interviews.example.com/interview/{record.token}" in message.get_content()

    page = client.get(response.headers["location"])
    assert f"Invitation sent to {record.candidate_email}" in page.text
    assert "Send again" in page.text


def test_mail_server_down_shows_friendly_error(client):
    FakeSMTP.fail_with = ConnectionRefusedError("refused")
    record = saved_interview()

    response = client.post(f"/setup/interviews/{record.id}/invite")
    assert response.status_code == 503
    assert "could not be sent" in response.text


@pytest.mark.parametrize("changes, message", [
    ({"status": "in_progress"}, "already started"),
    ({"status": "done"}, "already started"),
    ({"deadline": datetime.now() - timedelta(minutes=1)}, "deadline has passed"),
])
def test_no_invitation_after_start_or_deadline(client, changes, message):
    record = saved_interview(**changes)

    response = client.post(f"/setup/interviews/{record.id}/invite")
    assert response.status_code == 409
    assert message in response.text
    assert "Send invitation" not in response.text
    assert FakeSMTP.sent == []


def test_invite_unknown_interview_is_404(client):
    assert client.post("/setup/interviews/nope/invite").status_code == 404


# --- the link in the email, checked against the Interview stage's rules ---

def test_link_from_invitation_opens_the_interview(client):
    record = saved_interview()
    assert client.get(f"/interview/{record.token}").status_code == 200


@pytest.mark.parametrize("changes", [
    {"deadline": datetime.now() - timedelta(minutes=1)},
    {"status": "done"},
    {"status": "sent"},
])
def test_expired_or_used_link_cannot_start(client, changes):
    record = saved_interview(**changes)
    response = client.post(f"/interview/{record.token}/start")
    assert response.status_code == 409
