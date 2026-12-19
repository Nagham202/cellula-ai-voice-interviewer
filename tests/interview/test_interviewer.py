import json
from pathlib import Path

import pytest

from app.interview import interviewer
from app.schemas import Answer

SAMPLE = Path(__file__).parent.parent.parent / "samples" / "record_after_setup.json"
# The fake LLM always wants this follow-up (samples/fake_llm/follow_up.json)
FAKE_FOLLOW_UP = "Can you give a concrete example from a project you worked on?"


def new_record():
    """A record right after the setup stage, as a dict, like routes.py will give it."""
    return json.loads(SAMPLE.read_text())


def no_follow_ups(monkeypatch):
    monkeypatch.setattr(interviewer, "write_follow_up", lambda question, answer, cv: None)


def test_start_welcomes_and_asks_the_first_question():
    record = new_record()
    text = interviewer.start(record)
    assert text.startswith("Hello, and welcome")
    assert text.endswith(record["questions"][0]["text"])
    assert record["status"] == "in_progress"
    assert record["progress"]["index"] == 0


def test_answer_is_saved_then_one_follow_up_is_asked():
    record = new_record()
    interviewer.start(record)
    text = interviewer.reply(record, "I use try and except.", "answer", "media/answers/a_t1.webm", 0.0)
    assert text == FAKE_FOLLOW_UP
    assert record["answers"] == [{
        "question_id": 1, "text": "I use try and except.", "follow_up": False,
        "follow_up_question": None, "media": "media/answers/a_t1.webm", "camera_covered": 0.0,
    }]


def test_only_one_follow_up_for_each_question():
    record = new_record()
    interviewer.start(record)
    interviewer.reply(record, "I use try and except.", "answer")
    # the LLM wants another follow-up, but we move on to question 2
    text = interviewer.reply(record, "In my project I logged the errors.", "answer")
    assert text == record["questions"][1]["text"]

    follow_up_answer = record["answers"][1]
    assert follow_up_answer["question_id"] == 1
    assert follow_up_answer["follow_up"] is True
    assert follow_up_answer["follow_up_question"] == FAKE_FOLLOW_UP


def test_dont_know_moves_on_without_a_follow_up():
    record = new_record()
    interviewer.start(record)
    text = interviewer.reply(record, "Sorry, I don't know.", "dont_know")
    assert text == record["questions"][1]["text"]
    assert record["answers"][0]["text"] == "Sorry, I don't know."


@pytest.mark.parametrize("kind", ["repeat", "hint", "score", "go_back", "off_topic", "silence"])
def test_side_requests_never_count_as_answers(kind):
    record = new_record()
    interviewer.start(record)
    text = interviewer.reply(record, "Can you help me?", kind)
    assert record["answers"] == []
    # the same question is asked again
    assert text.endswith(record["questions"][0]["text"])


def test_clarify_explains_without_counting_as_an_answer():
    # the fake LLM's explanation is in samples/fake_llm/clarify.json
    record = new_record()
    interviewer.start(record)
    text = interviewer.reply(record, "What do you mean by exception class?", "clarify")
    assert text.startswith("Sure. A tool is a program")
    assert record["answers"] == []


def test_too_many_side_requests_move_on_with_an_empty_answer():
    record = new_record()
    interviewer.start(record)
    for _ in range(3):
        interviewer.reply(record, "What time is it?", "off_topic")
    text = interviewer.reply(record, "What time is it?", "off_topic")
    assert text == "Let's move on. " + record["questions"][1]["text"]
    assert record["answers"][0]["text"] == ""


def test_silence_twice_moves_on():
    record = new_record()
    interviewer.start(record)
    interviewer.reply(record, "", "silence")
    text = interviewer.reply(record, "", "silence")
    assert text.startswith("Let's move on.")
    assert record["answers"][0]["text"] == ""


def test_full_interview_ends_with_anything_to_add_then_closing(monkeypatch):
    no_follow_ups(monkeypatch)
    record = new_record()
    interviewer.start(record)
    for number in range(1, 6):
        text = interviewer.reply(record, f"My answer to question {number}.", "answer")
    assert text == interviewer.ADD_ANYTHING
    assert record["status"] == "in_progress"

    text = interviewer.reply(record, "No, thank you.", "answer")
    assert text == interviewer.CLOSING
    assert record["status"] == "done"
    # "No, thank you." stays in the conversation only, it is not an answer
    assert [answer["question_id"] for answer in record["answers"]] == [1, 2, 3, 4, 5]


def test_arabic_interview_uses_arabic_opening_and_repeat_reply():
    record = new_record()
    record["language"] = "ar"
    record["questions"][0]["text"] = "كيف تختبر واجهة API؟"
    opening = interviewer.start(record)
    assert "مرحبًا بك في المقابلة" in opening

    reply = interviewer.reply(record, "هل يمكنك تكرار السؤال؟", "repeat")
    assert reply.startswith("بالطبع، إليك السؤال مرة أخرى.")
    assert reply.endswith("كيف تختبر واجهة API؟")


def test_end_early_saves_empty_answers_for_the_rest(monkeypatch):
    no_follow_ups(monkeypatch)
    record = new_record()
    interviewer.start(record)
    interviewer.reply(record, "My first answer.", "answer")
    interviewer.end_early(record)
    assert record["status"] == "done"
    assert [answer["question_id"] for answer in record["answers"]] == [1, 2, 3, 4, 5]
    assert [answer["text"] for answer in record["answers"][1:]] == ["", "", "", ""]


def test_saved_answers_fit_the_team_schema():
    record = new_record()
    interviewer.start(record)
    interviewer.reply(record, "I use try and except.", "answer", "media/answers/a_t1.webm", 0.25)
    interviewer.reply(record, "I logged the errors.", "answer", "media/answers/a_t3.webm", 0.0)
    interviewer.end_early(record)
    # every answer must be accepted by the shared Answer model, or the store would refuse it
    for answer in record["answers"]:
        Answer.model_validate(answer)