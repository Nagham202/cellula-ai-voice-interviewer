import json
from pathlib import Path

from app import graph, store
from app.config import settings
from app.interview import nodes
from app.interview.stt import FAKE_TEXT
from app.schemas import Answer, InterviewRecord

SAMPLE = Path(__file__).parent.parent.parent / "samples" / "record_after_setup.json"


def setup_record(**changes):
    """The record right after the setup stage, with some fields changed."""
    record = InterviewRecord.model_validate(json.loads(SAMPLE.read_text()))
    return record.model_copy(update=changes)


def make_recording(name):
    """Save a fake recording, and return its web address."""
    path = Path(settings.media_dir) / "answers" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"a fake recording")
    return f"media/answers/{name}"


def test_every_question_gets_its_audio():
    record = setup_record()
    questions = nodes.speak_questions(record)["questions"]
    assert [q.text for q in questions] == [q.text for q in record.questions]
    for question in questions:
        assert question.audio.startswith("media/tts/")
        assert nodes.media_file(question.audio).exists()


def test_audio_made_before_is_kept():
    record = setup_record()
    record.questions[0].audio = "media/tts/made-before.wav"
    questions = nodes.speak_questions(record)["questions"]
    assert questions[0].audio == "media/tts/made-before.wav"


def test_only_a_recording_with_no_text_is_transcribed():
    record = setup_record(answers=[
        Answer(question_id=1, text="", media=make_recording("a_t1.webm")),
        Answer(question_id=2, text="My own words.", media=make_recording("a_t3.webm")),
        Answer(question_id=3, text="", media="media/answers/missing.webm"),
        Answer(question_id=4, text=""),
    ])
    texts = [answer.text for answer in nodes.transcribe_answers(record)["answers"]]
    assert texts == [FAKE_TEXT, "My own words.", "", ""]


def test_unanswered_questions_get_empty_answers_and_the_status_is_done():
    record = setup_record(status="in_progress", answers=[
        Answer(question_id=1, text="My answer."),
        Answer(question_id=1, text="My example.", follow_up=True, follow_up_question="Can you give an example?"),
    ])
    result = nodes.interviewer_agent(record)
    assert result["status"] == "done"
    assert [answer.question_id for answer in result["answers"]] == [1, 1, 2, 3, 4, 5]
    assert [answer.text for answer in result["answers"][2:]] == ["", "", "", ""]


def test_the_graph_closes_an_interview_that_was_left_open():
    # The candidate answered one question, then closed the page without pressing End interview
    record = setup_record(status="in_progress", answers=[Answer(question_id=1, text="My answer.")])
    store.create(record)

    saved = graph.run_stage("interview", record.id)
    assert saved.status == "done"
    assert [answer.question_id for answer in saved.answers] == [1, 2, 3, 4, 5]
    assert all(question.audio for question in saved.questions)

    # Only this stage's fields changed in the shared record
    before = record.model_dump()
    after = saved.model_dump()
    changed = {field for field in before if before[field] != after[field]}
    assert changed <= {"questions", "answers", "status"}