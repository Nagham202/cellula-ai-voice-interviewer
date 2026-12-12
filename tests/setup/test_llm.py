import pytest
from pydantic import TypeAdapter

from app import llm
from app.schemas import Question


def test_fake_questions_are_5_valid_questions_with_key_points():
    data = llm.ask_llm_json("any prompt", task="questions")
    items = [{"id": i, **q} for i, q in enumerate(data["questions"], start=1)]
    questions = TypeAdapter(list[Question]).validate_python(items)
    assert len(questions) == 5
    assert all(3 <= len(q.key_points) <= 4 for q in questions)


@pytest.mark.parametrize("task", ["questions", "follow_up", "score", "report", "email"])
def test_every_fake_reply_is_valid_json(task):
    assert llm.ask_llm_json("any prompt", task=task)


def test_unknown_task_gives_clear_error():
    with pytest.raises(llm.LLMError, match="No fake reply"):
        llm.ask_llm("hi", task="does_not_exist")


def test_code_fence_around_json_is_removed(monkeypatch):
    monkeypatch.setattr(llm, "ask_llm", lambda *args: '```json\n{"score": 3}\n```')
    assert llm.ask_llm_json("p", task="score") == {"score": 3}


def test_broken_json_is_retried_once(monkeypatch):
    replies = iter(["Sure! Here it is: {broken", '{"score": 5}'])
    monkeypatch.setattr(llm, "ask_llm", lambda *args: next(replies))
    assert llm.ask_llm_json("p", task="score") == {"score": 5}


def test_broken_json_twice_raises_llm_error(monkeypatch):
    monkeypatch.setattr(llm, "ask_llm", lambda *args: "not json")
    with pytest.raises(llm.LLMError, match="valid JSON"):
        llm.ask_llm_json("p", task="score")
