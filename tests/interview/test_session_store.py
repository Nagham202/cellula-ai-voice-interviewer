from app import store
from app.interview.session_store import load_session, save_session
from app.schemas import InterviewRecord


def make_session():
    return {
        "conversation": [{"role": "interviewer", "text": "Hello. First question?", "kind": "question"}],
        "progress": {"index": 0, "follow_up": None, "side_turns": 0, "stage": "questions",
                     "last_answer_id": ""},
    }


def test_no_session_before_the_interview_starts():
    assert load_session("a1") is None


def test_saved_session_comes_back_the_same():
    save_session("a1", make_session())
    assert load_session("a1") == make_session()


def test_saving_again_replaces_the_old_copy():
    session = make_session()
    save_session("a1", session)
    session["progress"]["index"] = 1
    session["conversation"].append({"role": "candidate", "text": "My answer", "kind": "answer"})
    save_session("a1", session)

    saved = load_session("a1")
    assert saved["progress"]["index"] == 1
    assert len(saved["conversation"]) == 2


def test_each_interview_has_its_own_session():
    save_session("a1", make_session())
    other = make_session()
    other["progress"]["index"] = 3
    save_session("b2", other)

    assert load_session("a1")["progress"]["index"] == 0
    assert load_session("b2")["progress"]["index"] == 3


def test_our_table_does_not_touch_the_shared_record():
    record = InterviewRecord(
        id="a1", candidate_name="Sara Example", candidate_email="sara@example.com",
        deadline="2026-12-20T23:59", job_text="Python developer", cv_text="2 years Python",
    )
    store.create(record)
    save_session("a1", make_session())
    assert store.get("a1") == record