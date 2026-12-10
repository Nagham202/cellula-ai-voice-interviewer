import pytest
from pydantic import ValidationError

from app.schemas import InterviewRecord

EXAMPLE = {
    "id": "a1b2c3",
    "status": "invited",
    "token": "fixed-test-token",
    "candidate_name": "Sara Example",
    "candidate_email": "candidate@example.com",
    "voice": "female",
    "deadline": "2026-12-20T23:59",
    "job_text": "...",
    "cv_text": "...",
    "questions": [
        {"id": 1, "text": "...", "skill": "Python",
         "key_points": ["...", "..."], "audio": "media/a1b2c3_q1.wav"}
    ],
    "answers": [
        {"question_id": 1, "text": "...", "follow_up": False},
        {"question_id": 1, "text": "...", "follow_up": True,
         "follow_up_question": "Can you give an example?"},
    ],
    "scores": [{"question_id": 1, "score": 4, "reason": "..."}],
    "report": {"strengths": ["..."], "weak_points": ["..."], "suggestion": "next round"},
    "email": {"subject": "...", "body": "...", "status": "draft"},
    "video": None,
}


def test_example_record_from_plan_is_valid():
    record = InterviewRecord.model_validate(EXAMPLE)
    assert record.questions[0].skill == "Python"
    assert record.scores[0].score == 4


def test_new_record_needs_only_setup_fields():
    record = InterviewRecord(
        id="x1", candidate_name="Sara Example", candidate_email="c@example.com",
        deadline="2026-12-20T23:59", job_text="job", cv_text="cv",
    )
    assert record.status == "invited"
    assert record.answers == [] and record.report is None


def test_each_new_record_gets_its_own_long_token():
    fields = dict(id="x1", candidate_name="A", candidate_email="a@example.com",
                  deadline="2026-12-20T23:59", job_text="j", cv_text="c")
    first, second = InterviewRecord(**fields), InterviewRecord(**fields)
    assert first.token != second.token
    assert len(first.token) >= 20


def test_score_outside_1_to_5_is_rejected():
    bad = {**EXAMPLE, "scores": [{"question_id": 1, "score": 7, "reason": "..."}]}
    with pytest.raises(ValidationError):
        InterviewRecord.model_validate(bad)


def test_unknown_status_is_rejected():
    with pytest.raises(ValidationError):
        InterviewRecord.model_validate({**EXAMPLE, "status": "finished"})
