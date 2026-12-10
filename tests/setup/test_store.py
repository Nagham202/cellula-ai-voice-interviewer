import pytest
from pydantic import ValidationError

from app import store
from app.schemas import InterviewRecord


def make_record(record_id="a1") -> InterviewRecord:
    return InterviewRecord(
        id=record_id, candidate_name="Sara Example",
        candidate_email="sara@example.com", deadline="2026-12-20T23:59",
        job_text="Python developer", cv_text="3 years of Python",
    )


def test_create_then_get_returns_same_record():
    record = make_record()
    store.create(record)
    assert store.get("a1") == record


def test_get_missing_returns_none():
    assert store.get("nope") is None


def test_get_by_token_finds_the_record():
    record = make_record()
    store.create(record)
    assert store.get_by_token(record.token).id == "a1"
    assert store.get_by_token("wrong-token") is None


def test_same_id_twice_is_refused():
    store.create(make_record())
    with pytest.raises(Exception):
        store.create(make_record())


def test_update_changes_only_given_fields():
    store.create(make_record())
    store.update_fields("a1", {"status": "in_progress"})
    saved = store.get("a1")
    assert saved.status == "in_progress"
    assert saved.job_text == "Python developer"


def test_review_save_does_not_erase_new_answers():
    store.create(make_record())
    old_copy_held_by_review = store.get("a1")

    store.update_fields("a1", {"answers": [{"question_id": 1, "text": "My answer"}]})
    store.update_fields("a1", {"scores": [{"question_id": 1, "score": 4, "reason": "ok"}]})

    saved = store.get("a1")
    assert old_copy_held_by_review.answers == []
    assert saved.answers[0].text == "My answer"
    assert saved.scores[0].score == 4


def test_invalid_update_is_rejected_and_nothing_is_saved():
    store.create(make_record())
    with pytest.raises(ValidationError):
        store.update_fields("a1", {"scores": [{"question_id": 1, "score": 9, "reason": "x"}]})
    assert store.get("a1").scores == []


def test_unknown_or_protected_fields_are_refused():
    store.create(make_record())
    with pytest.raises(ValueError):
        store.update_fields("a1", {"scroes": []})  # typo
    with pytest.raises(ValueError):
        store.update_fields("a1", {"token": "hacked"})


def test_update_missing_record_raises():
    with pytest.raises(KeyError):
        store.update_fields("nope", {"status": "done"})
