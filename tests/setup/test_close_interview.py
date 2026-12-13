"""The recruiter closes an interview the candidate started but never finished."""

from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app import store
from app.main import app
from app.schemas import Answer, InterviewRecord
from app.setup.closing import CloseError, answered_count, check_can_close
from tests.setup.test_samples import load


@pytest.fixture
def client():
    return TestClient(app)


def unfinished(days_left=-1, status="in_progress", save=True) -> InterviewRecord:
    # the candidate answered questions 1 and 2 (and one follow-up), then left
    record = InterviewRecord.model_validate(load("setup")).model_copy(update={
        "status": status,
        "deadline": datetime.now() + timedelta(days=days_left),
        "answers": [
            Answer(question_id=1, text="I use try and except."),
            Answer(question_id=1, text="For domain errors.", follow_up=True, follow_up_question="When?"),
            Answer(question_id=2, text="POST and 201."),
        ],
    })
    if save:
        store.create(record)
    return record


def test_answered_count_ignores_follow_ups_and_empty_answers():
    record = unfinished(save=False)
    record.answers.append(Answer(question_id=3, text="  "))
    assert answered_count(record) == 2


@pytest.mark.parametrize("status, days_left, allowed", [
    ("in_progress", -1, True),
    ("in_progress", 1, False),  # the candidate may still come back
    ("invited", -1, False),
    ("done", -1, False),
    ("sent", -1, False),
])
def test_who_can_be_closed(status, days_left, allowed):
    record = unfinished(days_left, status, save=False)
    if allowed:
        check_can_close(record)
    else:
        with pytest.raises(CloseError):
            check_can_close(record)


def test_page_offers_close_with_the_progress(client):
    record = unfinished()
    page = client.get(f"/setup/interviews/{record.id}")
    assert "Close interview" in page.text
    assert "answered 2 of 5 questions" in page.text


@pytest.mark.parametrize("status, days_left", [("in_progress", 1), ("invited", -1), ("done", -1)])
def test_no_close_button_otherwise(client, status, days_left):
    record = unfinished(days_left, status)
    assert "Close interview" not in client.get(f"/setup/interviews/{record.id}").text


def test_closing_keeps_answers_and_fills_the_rest(client):
    record = unfinished()
    response = client.post(f"/setup/interviews/{record.id}/close", follow_redirects=False)
    assert response.status_code == 303

    closed = store.get(record.id)
    assert closed.status == "done"
    assert [a.text for a in closed.answers[:3]] == [a.text for a in record.answers]
    empty = [a.question_id for a in closed.answers if a.text == ""]
    assert empty == [3, 4, 5]
    assert "Interview closed" in client.get(response.headers["location"]).text


def test_closing_changes_only_interview_fields(client):
    record = unfinished()
    before = store.get(record.id).model_dump(exclude={"questions", "answers", "status"})
    client.post(f"/setup/interviews/{record.id}/close")
    assert store.get(record.id).model_dump(exclude={"questions", "answers", "status"}) == before


def test_candidate_cannot_continue_after_closing(client):
    record = unfinished()
    client.post(f"/setup/interviews/{record.id}/close")
    assert client.post(f"/interview/{record.token}/start").status_code == 409


def test_closing_too_early_is_refused(client):
    record = unfinished(days_left=1)
    response = client.post(f"/setup/interviews/{record.id}/close")
    assert response.status_code == 409
    assert "until the deadline" in response.text
    assert store.get(record.id).status == "in_progress"


def test_a_failing_graph_leaves_the_interview_as_it_was(client, monkeypatch):
    from app.setup import routes

    def broken(stage, interview_id):
        raise RuntimeError("speech service down")

    monkeypatch.setattr(routes, "run_stage", broken)
    record = unfinished()
    response = client.post(f"/setup/interviews/{record.id}/close")
    assert response.status_code == 502
    assert "could not be closed" in response.text
    assert store.get(record.id).status == "in_progress"


def test_close_unknown_interview_is_404(client):
    assert client.post("/setup/interviews/nope/close").status_code == 404
