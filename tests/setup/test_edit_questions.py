"""The recruiter edits, adds, removes and reorders the generated questions."""

from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app import store
from app.main import app
from app.schemas import InterviewRecord
from app.setup.editing import EditError, build_questions
from tests.setup.test_samples import load


@pytest.fixture
def client():
    return TestClient(app)


def saved_interview(**changes) -> InterviewRecord:
    record = InterviewRecord.model_validate(load("setup"))
    record = record.model_copy(update={"deadline": datetime.now() + timedelta(days=3), **changes})
    store.create(record)
    return record


def form_from(questions):
    """What the edit form sends: one skill, text and key points box per question, in order."""
    return {
        "skill": [q["skill"] for q in questions],
        "text": [q["text"] for q in questions],
        "key_points": ["\n".join(q["key_points"]) for q in questions],
    }


def current_questions(record):
    return [q.model_dump() for q in record.questions]


# --- turning the form into questions ---

def test_questions_are_cleaned_and_numbered_in_order():
    questions = build_questions(
        ["  SQL ", "Docker", "Python"],
        ["How do joins work?", "Why use Docker?", "How do you handle errors?"],
        ["- inner vs left\n\n• keys", "images\ncontainers", "try/except"],
    )
    assert [q.id for q in questions] == [1, 2, 3]
    assert questions[0].skill == "SQL"
    assert questions[0].key_points == ["inner vs left", "keys"]


def test_an_empty_added_card_is_skipped():
    questions = build_questions(["A", "B", "C", ""], ["q1", "q2", "q3", "  "], ["p", "p", "p", ""])
    assert len(questions) == 3


@pytest.mark.parametrize("skills, texts, points, message", [
    (["A", "B"], ["q1", "q2"], ["p", "p"], "between 3 and 8"),
    (["A"] * 9, ["q"] * 9, ["p"] * 9, "between 3 and 8"),
    (["A", "B", "C"], ["q1", "", "q3"], ["p", "p", "p"], "Question 2 has no text"),
    (["A", "", "C"], ["q1", "q2", "q3"], ["p", "p", "p"], "Question 2 needs a skill"),
    (["A", "B", "C"], ["q1", "q2", "q3"], ["p", "p", " \n "], "Question 3 needs at least one key point"),
    (["A", "B", "C"], ["q1", "x" * 601, "q3"], ["p", "p", "p"], "Question 2 is too long"),
])
def test_problems_get_a_clear_message(skills, texts, points, message):
    with pytest.raises(EditError, match=message):
        build_questions(skills, texts, points)


# --- the pages ---

def test_interview_page_has_edit_button(client):
    record = saved_interview()
    page = client.get(f"/setup/interviews/{record.id}")
    assert f"/setup/interviews/{record.id}/edit" in page.text


def test_edit_page_shows_the_current_questions(client):
    record = saved_interview()
    page = client.get(f"/setup/interviews/{record.id}/edit")
    assert page.status_code == 200
    for q in record.questions:
        assert q.text in page.text
        assert q.key_points[0] in page.text


def test_saving_an_edited_question(client):
    record = saved_interview()
    questions = current_questions(record)
    questions[0]["text"] = "How do you find a slow SQL query?"
    questions[0]["key_points"] = ["EXPLAIN", "indexes"]

    response = client.post(f"/setup/interviews/{record.id}/questions", data=form_from(questions), follow_redirects=False)
    assert response.status_code == 303

    saved = store.get(record.id)
    assert saved.questions[0].text == "How do you find a slow SQL query?"
    assert saved.questions[0].key_points == ["EXPLAIN", "indexes"]
    assert "Questions saved" in client.get(response.headers["location"]).text


def test_adding_removing_and_reordering(client):
    record = saved_interview()
    questions = current_questions(record)
    new = {"skill": "Communication", "text": "How do you explain a bug to a manager?", "key_points": ["plain words"]}
    edited = [questions[2], questions[0], questions[1], new]  # 4 and 5 removed, order changed, one added

    client.post(f"/setup/interviews/{record.id}/questions", data=form_from(edited))

    saved = store.get(record.id)
    assert [q.text for q in saved.questions] == [q["text"] for q in edited]
    assert [q.id for q in saved.questions] == [1, 2, 3, 4]


def test_editing_changes_nothing_else(client):
    record = saved_interview()
    before = store.get(record.id).model_dump(exclude={"questions"})
    questions = current_questions(record)
    questions[1]["text"] = "Changed"

    client.post(f"/setup/interviews/{record.id}/questions", data=form_from(questions))
    assert store.get(record.id).model_dump(exclude={"questions"}) == before


def test_invalid_edit_keeps_what_was_typed(client):
    record = saved_interview()
    questions = current_questions(record)
    questions[1]["text"] = "My new wording that I don't want to lose"
    questions[2]["key_points"] = []

    response = client.post(f"/setup/interviews/{record.id}/questions", data=form_from(questions))
    assert response.status_code == 400
    assert "Question 3 needs at least one key point" in response.text
    assert "My new wording that I don&#39;t want to lose" in response.text
    assert store.get(record.id).questions == record.questions  # nothing saved


def test_a_broken_form_is_refused_politely(client):
    record = saved_interview()
    response = client.post(f"/setup/interviews/{record.id}/questions",
                           data={"skill": ["A", "B", "C"], "text": ["q1", "q2"], "key_points": ["p"]})
    assert response.status_code == 400
    assert "incomplete" in response.text


@pytest.mark.parametrize("status", ["in_progress", "done", "sent"])
def test_questions_are_locked_once_the_interview_starts(client, status):
    record = saved_interview(status=status)

    page = client.get(f"/setup/interviews/{record.id}")
    assert f"/setup/interviews/{record.id}/edit" not in page.text
    assert client.get(f"/setup/interviews/{record.id}/edit").status_code == 409

    response = client.post(f"/setup/interviews/{record.id}/questions", data=form_from(current_questions(record)))
    assert response.status_code == 409
    assert "already started" in response.text


def test_unknown_interview_is_404(client):
    assert client.get("/setup/interviews/nope/edit").status_code == 404
    assert client.post("/setup/interviews/nope/questions", data={}).status_code == 404
