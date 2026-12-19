import pytest
from fastapi.testclient import TestClient

from app import store
from app.mailer import MailError
from app.main import app
from app.schemas import CvScore
from app.setup.team_settings import AutoInvite, load_auto_invite, save_auto_invite, should_auto_invite
from tests.setup.test_recruiter_page import form, post

client = TestClient(app)


@pytest.fixture
def outbox(monkeypatch):
    sent = []
    monkeypatch.setattr("app.setup.invitation.send_email", lambda to, subject, body: sent.append(to))
    return sent


def score(value):
    return CvScore(score=value, reason="test")


def test_auto_invite_is_off_until_the_team_turns_it_on():
    assert load_auto_invite() == AutoInvite(enabled=False, min_score=60)


@pytest.mark.parametrize("value, expected", [(59, False), (60, True), (95, True)])
def test_rule_sends_from_the_minimum_score_up(value, expected):
    assert should_auto_invite(score(value), AutoInvite(enabled=True, min_score=60)) is expected


def test_rule_never_sends_when_off_or_without_a_score():
    assert not should_auto_invite(score(100), AutoInvite(enabled=False))
    assert not should_auto_invite(None, AutoInvite(enabled=True, min_score=0))


def test_high_cv_score_sends_the_invitation_on_create(outbox):
    save_auto_invite(AutoInvite(enabled=True, min_score=60))  # the fake CV score is 80
    response = post(form())
    assert response.headers["location"].endswith("?auto_sent=true")
    record = store.list_all()[0]
    assert outbox == ["sara@example.com"]
    assert record.invitation_sent == "auto"
    page = client.get(response.headers["location"])
    assert "sent automatically" in page.text
    assert "Send again" in page.text


def test_low_cv_score_waits_for_send_anyway(outbox):
    save_auto_invite(AutoInvite(enabled=True, min_score=90))
    response = post(form())
    record = store.list_all()[0]
    assert outbox == [] and record.invitation_sent is None
    page = client.get(response.headers["location"])
    assert "below 90" in page.text
    assert "Send anyway" in page.text

    client.post(f"/setup/interviews/{record.id}/invite", follow_redirects=False)
    assert outbox == ["sara@example.com"]
    assert store.get(record.id).invitation_sent == "manual"


def test_nothing_is_sent_automatically_when_off(outbox):
    response = post(form())
    assert response.headers["location"].endswith(store.list_all()[0].id)
    assert outbox == []
    assert "Send invitation" in client.get(response.headers["location"]).text


def test_failed_automatic_email_still_saves_the_interview(monkeypatch):
    def mail_down(*args):
        raise MailError("no mail server")

    monkeypatch.setattr("app.setup.invitation.send_email", mail_down)
    save_auto_invite(AutoInvite(enabled=True, min_score=60))
    response = post(form())
    assert response.headers["location"].endswith("?auto_failed=true")
    record = store.list_all()[0]
    assert len(record.questions) == 5 and record.invitation_sent is None
    page = client.get(response.headers["location"])
    assert "could not be sent" in page.text
    assert "Send invitation" in page.text


def test_settings_page_saves_the_rule():
    assert "Minimum CV score" in client.get("/setup/settings").text
    response = client.post("/setup/settings", data={"auto_invite": "on", "min_score": "70"},
                           follow_redirects=False)
    assert response.status_code == 303
    assert load_auto_invite() == AutoInvite(enabled=True, min_score=70)

    client.post("/setup/settings", data={"min_score": "70"})  # unticked box
    assert load_auto_invite().enabled is False


@pytest.mark.parametrize("bad", ["101", "-1", "sixty", ""])
def test_settings_page_refuses_a_bad_score(bad):
    response = client.post("/setup/settings", data={"auto_invite": "on", "min_score": bad})
    assert response.status_code == 400
    assert "from 0 to 100" in response.text
    assert load_auto_invite() == AutoInvite()
