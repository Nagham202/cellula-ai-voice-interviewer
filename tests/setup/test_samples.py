import json
from pathlib import Path

import pytest

from app.schemas import InterviewRecord

SAMPLES = Path(__file__).parent.parent.parent / "samples"


def load(name: str) -> dict:
    return json.loads((SAMPLES / f"record_after_{name}.json").read_text())


@pytest.mark.parametrize("name", ["setup", "interview", "review"])
def test_sample_record_is_valid(name):
    InterviewRecord.model_validate(load(name))


def changed_fields(before: dict, after: dict) -> set:
    return {key for key in after if before.get(key) != after.get(key)}


def without_audio(questions: list) -> list:
    return [{k: v for k, v in q.items() if k != "audio"} for q in questions]


def test_interview_stage_changes_only_its_own_fields():
    setup, interview = load("setup"), load("interview")
    assert changed_fields(setup, interview) <= {"questions", "answers", "status"}
    # the interview stage may only add audio to the questions
    assert without_audio(setup["questions"]) == without_audio(interview["questions"])


def test_review_stage_changes_only_its_own_fields():
    assert changed_fields(load("interview"), load("review")) <= {
        "scores", "report", "email", "status"
    }


def test_status_follows_the_stages():
    assert load("setup")["status"] == "invited"
    assert load("interview")["status"] == "done"
    assert load("review")["email"]["status"] == "draft"


def test_every_answered_question_has_one_score():
    review = load("review")
    answered = {a["question_id"] for a in review["answers"]}
    assert answered == {s["question_id"] for s in review["scores"]}
