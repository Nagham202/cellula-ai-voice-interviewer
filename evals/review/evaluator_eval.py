"""Evaluate the Review score agent on 30 hand-labelled answers.

Run with a configured provider:
    LLM_PROVIDER=groq python -m evals.review.evaluator_eval
    LLM_PROVIDER=ollama python -m evals.review.evaluator_eval

The fake provider is useful for wiring tests but is not a real result.
"""

import json
import time
from datetime import datetime
from pathlib import Path

from app.config import settings
from app.review.nodes import evaluate_answer
from app.schemas import Answer, InterviewRecord, Question

CASES_FILE = Path(__file__).parent / "evaluator_cases.json"
RESULTS_DIR = Path(__file__).parent.parent / "results"
PAUSE_SECONDS = 2


def load_cases():
    data = json.loads(CASES_FILE.read_text())
    data["cases"] = [
        {**case, "job_text": data["job_text"], "cv_text": data["cv_text"]}
        for case in data["cases"]
    ]
    return data


def model_name():
    if settings.llm_provider == "groq":
        return settings.groq_model
    if settings.llm_provider == "ollama":
        return settings.ollama_model
    return "fake"


def make_state(case):
    question = Question(
        id=1,
        text=case["question"],
        skill=case["skill"],
        key_points=case["key_points"],
    )
    answer = Answer(question_id=1, text=case["answer"])
    return InterviewRecord(
        id=f"eval-{case['id']}",
        candidate_name="Evaluation Candidate",
        candidate_email="evaluation@example.com",
        deadline="2030-01-01T12:00",
        job_text=case["job_text"],
        cv_text=case["cv_text"],
        questions=[question],
        answers=[answer],
    ), question, [answer]


def run_eval(cases, pause=0):
    results = []
    for number, case in enumerate(cases):
        if number and pause:
            time.sleep(pause)
        state, question, answers = make_state(case)
        begin = time.perf_counter()
        try:
            got = evaluate_answer(state, question, answers)
            got_score = got.score
            reason = got.reason
            error = None
        except Exception as exc:
            got_score = None
            reason = ""
            error = str(exc)
        results.append({
            "id": case["id"],
            "expected": case["score"],
            "got": got_score,
            "reason": reason,
            "error": error,
            "seconds": round(time.perf_counter() - begin, 2),
        })
    return results


def summarize(results):
    completed = [row for row in results if row["error"] is None and row["got"] is not None]
    exact = sum(row["got"] == row["expected"] for row in completed)
    within_one = sum(abs(row["got"] - row["expected"]) <= 1 for row in completed)
    total_absolute_error = sum(abs(row["got"] - row["expected"]) for row in completed)

    per_expected = {}
    for expected in range(1, 6):
        rows = [row for row in completed if row["expected"] == expected]
        if rows:
            exact_for_score = sum(row["got"] == expected for row in rows)
            per_expected[str(expected)] = {
                "cases": len(rows),
                "exact": exact_for_score,
                "accuracy": round(exact_for_score / len(rows), 3),
            }

    seconds = [row["seconds"] for row in completed]
    confusion = {}
    for expected in range(1, 6):
        confusion[str(expected)] = {}
        for got in range(1, 6):
            confusion[str(expected)][str(got)] = sum(
                row["expected"] == expected and row["got"] == got
                for row in completed
            )

    return {
        "provider": settings.llm_provider,
        "model": model_name(),
        "date": datetime.now().isoformat(timespec="minutes"),
        "dataset_size": len(results),
        "completed": len(completed),
        "exact_accuracy": (
            f"{exact}/{len(completed)}"
            if completed else "0/0"
        ),
        "exact_accuracy_rate": round(exact / len(completed), 3) if completed else 0,
        "within_one_accuracy": (
            f"{within_one}/{len(completed)}"
            if completed else "0/0"
        ),
        "within_one_accuracy_rate": round(within_one / len(completed), 3) if completed else 0,
        "mean_absolute_error": (
            round(total_absolute_error / len(completed), 3)
            if completed else None
        ),
        "per_expected_score": per_expected,
        "confusion_matrix": confusion,
        "errors": [
            {"id": row["id"], "error": row["error"]}
            for row in results if row["error"]
        ],
        "average_seconds": round(sum(seconds) / len(seconds), 2) if seconds else 0,
        "slowest_seconds": max(seconds) if seconds else 0,
        "cases": results,
    }


def compare_groq_ollama(groq_report=None, ollama_report=None):
    comparison = {}
    for name, report in (("groq", groq_report), ("ollama", ollama_report)):
        if report:
            comparison[name] = {
                "model": report["model"],
                "exact_accuracy": report["exact_accuracy"],
                "within_one_accuracy": report["within_one_accuracy"],
                "mean_absolute_error": report["mean_absolute_error"],
                "average_seconds": report["average_seconds"],
                "errors": len(report["errors"]),
            }
        else:
            comparison[name] = None
    return comparison


def main():
    data = load_cases()
    pause = PAUSE_SECONDS if settings.llm_provider == "groq" else 0
    report = summarize(run_eval(data["cases"], pause))

    print(f"Evaluator on {report['dataset_size']} answers, {report['provider']} ({report['model']})")
    print(f"Completed: {report['completed']}/{report['dataset_size']}")
    print(f"Exact accuracy: {report['exact_accuracy']} ({report['exact_accuracy_rate']:.1%})")
    print(f"Within-one accuracy: {report['within_one_accuracy']} ({report['within_one_accuracy_rate']:.1%})")
    print(f"Mean absolute error: {report['mean_absolute_error']}")
    print(f"Average {report['average_seconds']}s, slowest {report['slowest_seconds']}s")
    for expected, metrics in report["per_expected_score"].items():
        print(f"  Score {expected}: {metrics['exact']}/{metrics['cases']} ({metrics['accuracy']:.1%})")
    for error in report["errors"]:
        print(f"  {error['id']}: error {error['error']}")

    if report["provider"] == "fake":
        print("Fake output is a wiring check and was not saved as a real provider result.")
        return

    RESULTS_DIR.mkdir(exist_ok=True)
    path = RESULTS_DIR / f"review_evaluator_{report['provider']}.json"
    path.write_text(json.dumps(report, indent=2))
    print(f"Saved in {path}")


if __name__ == "__main__":
    main()
