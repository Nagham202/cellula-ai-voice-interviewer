import json
from pathlib import Path

from app.interview import interviewer, writer

SAMPLE = Path(__file__).parent.parent.parent / "samples" / "record_after_setup.json"
QUESTION = "How would you test a function that calls an external API?"


def keep_what_the_llm_is_asked(monkeypatch):
    """Replace the LLM with one that keeps its prompt and system message."""
    asked = {}

    def fake_ask(prompt, task, system=""):
        asked["prompt"] = prompt
        asked["system"] = system
        return {"needs_follow_up": True,
                "question": "Your CV mentions a payment API. How did you fake it in your tests?"}

    monkeypatch.setattr(writer, "ask_llm_json", fake_ask)
    return asked


def test_the_follow_up_sees_the_cv(monkeypatch):
    asked = keep_what_the_llm_is_asked(monkeypatch)
    cv = "Wrote pytest tests with fake objects for the payment API"
    text = writer.write_follow_up(QUESTION, "I would mock it.", cv)
    assert cv in asked["prompt"]
    assert "CV" in asked["system"]
    assert text.startswith("Your CV mentions")


def test_a_long_cv_is_cut_and_a_missing_cv_is_said_plainly(monkeypatch):
    asked = keep_what_the_llm_is_asked(monkeypatch)
    writer.write_follow_up(QUESTION, "I would mock it.", "x" * 10000)
    assert "x" * writer.MAX_CV_CHARS in asked["prompt"]
    assert "x" * (writer.MAX_CV_CHARS + 1) not in asked["prompt"]

    writer.write_follow_up(QUESTION, "I would mock it.")
    assert "(no CV)" in asked["prompt"]


def test_the_interviewer_gives_the_cv_to_the_writer(monkeypatch):
    given = {}

    def fake_write(question, answer, cv):
        given["cv"] = cv
        return None

    monkeypatch.setattr(interviewer, "write_follow_up", fake_write)
    record = json.loads(SAMPLE.read_text())
    interviewer.start(record)
    interviewer.reply(record, "I would mock the API.", "answer")
    assert given["cv"] == record["cv_text"]