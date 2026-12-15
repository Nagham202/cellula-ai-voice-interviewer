import json
from collections import Counter
from typing import get_args

from app.interview.classifier import Kind
from evals.interview import classifier_eval

KINDS = get_args(Kind.model_fields["kind"].annotation)


def test_every_case_is_valid():
    data = json.loads(classifier_eval.CASES_FILE.read_text())
    for case in data["cases"]:
        assert case["question"] in data["questions"]
        assert case["kind"] in KINDS
        assert case["said"].strip()
    # every kind is tested, and no sentence is there twice
    counts = Counter(case["kind"] for case in data["cases"])
    assert all(counts[kind] >= 5 for kind in KINDS)
    sentences = [case["said"] for case in data["cases"]]
    assert len(sentences) == len(set(sentences))


def test_the_counting_is_right():
    # The fake LLM always says "answer" (samples/fake_llm/classify.json),
    # so only the 5 answer sentences are right
    report = classifier_eval.summarize(classifier_eval.run_eval(classifier_eval.load_cases()))
    assert report["accuracy"] == "5/40 (12%)"
    assert report["per_kind"]["answer"] == "5/5"
    assert report["per_kind"]["repeat"] == "0/5"
    assert report["errors"] == 0
    assert len(report["mistakes"]) == 35


def test_a_failing_llm_counts_as_an_error_not_as_an_answer(monkeypatch):
    def broken(said, question):
        raise RuntimeError("Groq is down")

    monkeypatch.setattr(classifier_eval, "ask_kind", broken)
    report = classifier_eval.summarize(classifier_eval.run_eval(classifier_eval.load_cases()))
    assert report["accuracy"] == "0/40 (0%)"
    assert report["errors"] == 40


def test_each_model_gets_its_own_file():
    report = {"provider": "groq", "model": "openai/gpt-oss-20b"}
    assert classifier_eval.result_file(report).name == "interview_classifier_groq_openai-gpt-oss-20b.json"
    report = {"provider": "ollama", "model": "qwen2.5:3b"}
    assert classifier_eval.result_file(report).name == "interview_classifier_ollama_qwen2.5-3b.json"