import pytest

from app.interview import classifier, writer
from app.llm import LLMUnavailableError

QUESTION = "Tell me about a time you had to learn a new tool quickly."


def llm_replies(monkeypatch, module, reply):
    """Make the LLM give this reply, or raise it if it is an error."""
    def fake_ask(prompt, task, system=""):
        if isinstance(reply, Exception):
            raise reply
        return reply
    monkeypatch.setattr(module, "ask_llm_json", fake_ask)


# The classifier

def test_empty_words_are_silence_without_asking_the_llm(monkeypatch):
    llm_replies(monkeypatch, classifier, LLMUnavailableError("must not be called"))
    assert classifier.classify("   ", QUESTION) == "silence"


def test_classifier_uses_the_llm_reply():
    # the fake LLM replies with samples/fake_llm/classify.json
    assert classifier.classify("I learned Docker in one week.", QUESTION) == "answer"


def test_classifier_reads_other_kinds(monkeypatch):
    llm_replies(monkeypatch, classifier, {"kind": "repeat"})
    assert classifier.classify("Can you say that again?", QUESTION) == "repeat"


@pytest.mark.parametrize("reply", [{"kind": "dance"}, {"other": "answer"}, LLMUnavailableError("down")])
def test_classifier_counts_it_as_an_answer_when_the_llm_fails(monkeypatch, reply):
    llm_replies(monkeypatch, classifier, reply)
    assert classifier.classify("I learned Docker in one week.", QUESTION) == "answer"


# The follow-up

def test_follow_up_uses_the_llm_reply():
    # the fake LLM replies with samples/fake_llm/follow_up.json
    assert writer.write_follow_up(QUESTION, "Docker.").endswith("?")


@pytest.mark.parametrize("reply", [
    {"needs_follow_up": False, "question": ""},
    {"needs_follow_up": True, "question": "Tell me more."},           # not a question
    {"needs_follow_up": True, "question": "Why " + "very " * 60 + "?"},  # too long
    LLMUnavailableError("down"),
])
def test_no_follow_up_when_not_needed_or_not_usable(monkeypatch, reply):
    llm_replies(monkeypatch, writer, reply)
    assert writer.write_follow_up(QUESTION, "Docker.") is None


# Clarify

def test_explain_uses_the_llm_reply():
    # the fake LLM replies with samples/fake_llm/clarify.json
    assert writer.explain(QUESTION, "What is a tool?", QUESTION)


def test_explain_gives_nothing_when_the_llm_fails(monkeypatch):
    llm_replies(monkeypatch, writer, LLMUnavailableError("down"))
    assert writer.explain(QUESTION, "What is a tool?", QUESTION) is None