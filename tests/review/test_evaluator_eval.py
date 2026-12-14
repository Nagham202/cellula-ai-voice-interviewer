import json
from pathlib import Path

from evals.review.evaluator_eval import (
    compare_groq_ollama,
    load_cases,
    summarize,
)


CASES_FILE = Path(__file__).parents[2] / "evals" / "review" / "evaluator_cases.json"


def test_evaluator_dataset_has_exactly_30_cases():
    data = json.loads(CASES_FILE.read_text())
    assert len(data["cases"]) == 30
    assert len({case["id"] for case in data["cases"]}) == 30


def test_load_cases_adds_shared_context():
    data = load_cases()
    assert len(data["cases"]) == 30
    assert all(case["job_text"] for case in data["cases"])
    assert all(case["cv_text"] for case in data["cases"])


def test_summarize_calculates_accuracy_mae_and_errors():
    results = [
        {"id": "a", "expected": 5, "got": 5, "reason": "complete", "error": None, "seconds": 1.0},
        {"id": "b", "expected": 3, "got": 2, "reason": "partial", "error": None, "seconds": 2.0},
        {"id": "c", "expected": 1, "got": None, "reason": "", "error": "provider unavailable", "seconds": 3.0},
    ]

    report = summarize(results)

    assert report["dataset_size"] == 3
    assert report["completed"] == 2
    assert report["exact_accuracy"] == "1/2"
    assert report["exact_accuracy_rate"] == 0.5
    assert report["within_one_accuracy"] == "2/2"
    assert report["within_one_accuracy_rate"] == 1.0
    assert report["mean_absolute_error"] == 0.5
    assert len(report["errors"]) == 1
    assert report["average_seconds"] == 1.5


def test_compare_groq_ollama_handles_missing_results():
    groq = {
        "model": "openai/gpt-oss-120b",
        "exact_accuracy": "20/30",
        "within_one_accuracy": "29/30",
        "mean_absolute_error": 0.4,
        "average_seconds": 2.4,
        "errors": [],
    }

    comparison = compare_groq_ollama(groq, None)

    assert comparison["groq"]["model"] == "openai/gpt-oss-120b"
    assert comparison["ollama"] is None
