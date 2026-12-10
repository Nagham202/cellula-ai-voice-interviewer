import pytest

from app import graph, store
from app.schemas import InterviewRecord


def new_record() -> InterviewRecord:
    return InterviewRecord(
        id="e2e1", candidate_name="Sara Example", candidate_email="sara@example.com",
        deadline="2026-12-20T23:59", job_text="Python developer", cv_text="2 years Python",
    )


def test_full_interview_runs_end_to_end_with_fakes():
    final = graph.run_full_interview(new_record())

    assert len(final.questions) == 5
    assert all(q.audio for q in final.questions)
    assert final.answers and final.status == "done"
    assert len(final.scores) == 5
    assert final.report.suggestion == "next round"
    assert final.email.status == "draft"


def test_stage_cannot_overwrite_another_stages_fields(monkeypatch):
    store.create(new_record())

    def buggy_review_node(state):
        return {"job_text": "OVERWRITTEN", "scores": [{"question_id": 1, "score": 3, "reason": "ok"}]}

    monkeypatch.setitem(graph.GRAPHS, "review", graph._chain(buggy_review_node))
    saved = graph.run_stage("review", "e2e1")
    assert saved.job_text == "Python developer"
    assert saved.scores[0].score == 3


def test_stage_does_not_write_back_fields_it_did_not_change(monkeypatch):
    store.create(new_record())

    def review_node_that_only_scores(state):
        # another stage saves while this graph is still running
        store.update_fields("e2e1", {"status": "done"})
        return {"scores": [{"question_id": 1, "score": 4, "reason": "ok"}]}

    monkeypatch.setitem(graph.GRAPHS, "review", graph._chain(review_node_that_only_scores))
    saved = graph.run_stage("review", "e2e1")
    assert saved.status == "done"


def test_run_stage_on_missing_record_raises():
    with pytest.raises(KeyError):
        graph.run_stage("setup", "nope")
