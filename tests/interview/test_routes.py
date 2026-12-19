import json
from datetime import datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from app import graph, store
from app.config import settings
from app.interview import stt
from app.interview.session_store import load_session
from app.interview.stt import FAKE_TEXT
from app.main import app
from app.schemas import InterviewRecord

client = TestClient(app)

SAMPLE = Path(__file__).parent.parent.parent / "samples" / "record_after_setup.json"
TOKEN = "sample-token-a1b2c3"


def create_interview(days_left=7, language="en"):
    """Save the setup sample as a new interview, with a deadline `days_left` days from now."""
    data = json.loads(SAMPLE.read_text())
    data["deadline"] = (datetime.now() + timedelta(days=days_left)).isoformat()
    data["language"] = language
    record = InterviewRecord.model_validate(data)
    store.create(record)
    return record


def send_answer(answer_id="1", camera_covered=0.0):
    return client.post(
        f"/interview/{TOKEN}/turn",
        files={"file": ("answer.webm", b"a fake recording", "video/webm")},
        data={"answer_id": answer_id, "camera_covered": str(camera_covered)},
    )


def file_of(address):
    """Where a /media/... web address is on disk."""
    return Path(settings.media_dir) / address.removeprefix("/").removeprefix("media/")


def test_the_page_is_served():
    record = create_interview()
    response = client.get(f"/interview/{record.token}")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]


def test_candidate_page_uses_saved_language_not_browser_cookie():
    record = create_interview(language="ar")
    client.cookies.set("ui_language", "en")
    response = client.get(f"/interview/{record.token}")
    assert response.status_code == 200
    assert '<html lang="ar" dir="rtl">' in response.text


def test_unknown_link_cannot_start():
    assert client.post("/interview/wrong-token/start").status_code == 404


def test_start_speaks_the_welcome_and_saves_the_status():
    record = create_interview()
    response = client.post(f"/interview/{TOKEN}/start")
    assert response.status_code == 200
    turn = response.json()
    assert turn["number"] == 1 and turn["total"] == 5 and turn["done"] is False
    assert file_of(turn["audio_url"]).exists()
    assert file_of(turn["filler_url"]).exists()

    assert store.get(record.id).status == "in_progress"
    assert len(load_session(record.id)["conversation"]) == 1


def test_opening_the_page_again_does_not_start_over():
    record = create_interview()
    first = client.post(f"/interview/{TOKEN}/start").json()
    again = client.post(f"/interview/{TOKEN}/start").json()
    assert again["audio_url"] == first["audio_url"]
    assert len(load_session(record.id)["conversation"]) == 1


def test_expired_link_cannot_start():
    record = create_interview(days_left=-1)
    assert client.post(f"/interview/{TOKEN}/start").status_code == 409
    assert store.get(record.id).status == "invited"


def test_answer_is_saved_with_its_video():
    record = create_interview()
    client.post(f"/interview/{TOKEN}/start")
    response = send_answer(camera_covered=0.25)
    assert response.status_code == 200

    answer = store.get(record.id).answers[0]
    assert answer.text == FAKE_TEXT
    assert answer.camera_covered == 0.25
    assert answer.media.startswith("media/answers/")
    assert file_of(answer.media).read_bytes() == b"a fake recording"


def test_the_same_answer_sent_twice_is_taken_once():
    record = create_interview()
    client.post(f"/interview/{TOKEN}/start")
    first = send_answer(answer_id="1700000000000").json()
    again = send_answer(answer_id="1700000000000").json()
    assert again == first
    assert len(store.get(record.id).answers) == 1


def test_answer_before_start_is_refused():
    create_interview()
    assert send_answer().status_code == 409


def test_full_interview_in_fake_mode():
    record = create_interview()
    client.post(f"/interview/{TOKEN}/start")

    # The fake LLM always asks one follow-up, so: 5 questions x 2 turns, then "anything to add?"
    for number in range(1, 12):
        turn = send_answer(answer_id=str(number)).json()
    assert turn["done"] is True

    saved = store.get(record.id)
    assert saved.status == "done"
    assert [a.question_id for a in saved.answers] == [1, 1, 2, 2, 3, 3, 4, 4, 5, 5]
    assert [a.follow_up for a in saved.answers] == [False, True] * 5
    # the interview graph ran after the last reply, so every question has its audio
    assert all(q.audio for q in saved.questions)

    # Only this stage's fields changed in the shared record
    before = record.model_dump()
    after = saved.model_dump()
    changed = {field for field in before if before[field] != after[field]}
    assert changed <= {"questions", "answers", "status"}

    # The link does not work after the end
    assert client.post(f"/interview/{TOKEN}/start").status_code == 409


def test_ending_early_saves_empty_answers_for_the_rest():
    record = create_interview()
    client.post(f"/interview/{TOKEN}/start")
    send_answer()
    assert client.post(f"/interview/{TOKEN}/end").json() == {"done": True}

    saved = store.get(record.id)
    assert saved.status == "done"
    assert [a.question_id for a in saved.answers] == [1, 2, 3, 4, 5]
    assert [a.text for a in saved.answers[1:]] == ["", "", "", ""]
    assert all(q.audio for q in saved.questions)
    # nothing more can be sent after the end
    assert send_answer(answer_id="2").status_code == 409


def test_a_failing_graph_does_not_break_the_end(monkeypatch):
    def broken_graph(stage, interview_id):
        raise RuntimeError("the graph broke")

    monkeypatch.setattr(graph, "run_stage", broken_graph)
    record = create_interview()
    client.post(f"/interview/{TOKEN}/start")
    assert client.post(f"/interview/{TOKEN}/end").status_code == 200
    # the answers saved by the live interview are still there
    assert store.get(record.id).status == "done"


def test_unreadable_recording_is_treated_as_silence(monkeypatch):
    # with a real provider the recording is decoded; "a fake recording" is not audio
    monkeypatch.setattr(stt.speech, "stt_provider", "groq")
    create_interview()
    client.post(f"/interview/{TOKEN}/start")

    reply = send_answer()

    assert reply.status_code == 200
    assert reply.json()["number"] == 1
