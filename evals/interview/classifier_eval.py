"""Measure the classifier on hand-labelled sentences.

Run it from the project folder, with the LLM you want to measure set in .env:
    python -m evals.interview.classifier_eval

Or choose the model for one run only, without changing .env:
    LLM_PROVIDER=groq GROQ_MODEL=openai/gpt-oss-20b python -m evals.interview.classifier_eval

The sentences and their right kinds are in classifier_cases.json.
The result is printed, and saved in evals/results/."""
import json
import time
from datetime import datetime
from pathlib import Path

from app.config import settings
from app.interview.classifier import ask_kind

CASES_FILE = Path(__file__).parent / "classifier_cases.json"
RESULTS_DIR = Path(__file__).parent.parent / "results"

# Groq's free plan allows 30 requests and 8,000 tokens a minute.
# One call uses about 700 tokens with the model's thinking, so we wait 6 seconds between calls.
PAUSE_SECONDS = 6


def load_cases():
    """Read the sentences, and put the full question text in each one."""
    data = json.loads(CASES_FILE.read_text())
    cases = []
    for case in data["cases"]:
        cases.append({"question": data["questions"][case["question"]], "said": case["said"], "kind": case["kind"]})
    return cases


def run_eval(cases, pause=0):
    """Ask the LLM about every sentence. A failure is saved as an error, never as a kind."""
    results = []
    for case in cases:
        begin = time.perf_counter()
        try:
            got = ask_kind(case["said"], case["question"])
        except Exception as error:
            got = f"error: {error}"
        seconds = time.perf_counter() - begin
        results.append({"said": case["said"], "kind": case["kind"], "got": got, "seconds": round(seconds, 2)})
        time.sleep(pause)
    return results


def summarize(results):
    """Count what the LLM got right: in total, for each kind, and how long it took."""
    right = [r for r in results if r["got"] == r["kind"]]
    per_kind = {}
    for kind in dict.fromkeys(r["kind"] for r in results):
        of_kind = [r for r in results if r["kind"] == kind]
        right_of_kind = [r for r in of_kind if r["got"] == kind]
        per_kind[kind] = f"{len(right_of_kind)}/{len(of_kind)}"
    seconds = [r["seconds"] for r in results]
    return {
        "provider": settings.llm_provider,
        "model": model_name(),
        "date": datetime.now().isoformat(timespec="minutes"),
        "accuracy": f"{len(right)}/{len(results)} ({len(right) / len(results):.0%})",
        "per_kind": per_kind,
        "errors": len([r for r in results if r["got"].startswith("error")]),
        "average_seconds": round(sum(seconds) / len(seconds), 2),
        "slowest_seconds": max(seconds),
        "mistakes": [{"said": r["said"], "expected": r["kind"], "got": r["got"]}
                     for r in results if r["got"] != r["kind"]],
    }


def model_name():
    if settings.llm_provider == "groq":
        return settings.groq_model
    if settings.llm_provider == "ollama":
        return settings.ollama_model
    return "fake"


def result_file(report):
    """Each model gets its own file, so measuring one model never deletes another's result.
    A file name can't have "/" or ":", so openai/gpt-oss-20b becomes openai-gpt-oss-20b."""
    model = report["model"].replace("/", "-").replace(":", "-")
    return RESULTS_DIR / f"interview_classifier_{report['provider']}_{model}.json"


def main():
    cases = load_cases()
    pause = PAUSE_SECONDS if settings.llm_provider == "groq" else 0
    report = summarize(run_eval(cases, pause))

    print(f"Classifier on {len(cases)} sentences, {report['provider']} ({report['model']})")
    print(f"Accuracy: {report['accuracy']}")
    for kind, score in report["per_kind"].items():
        print(f"  {kind:<10} {score}")
    print(f"Average {report['average_seconds']}s, slowest {report['slowest_seconds']}s, errors {report['errors']}")
    for mistake in report["mistakes"]:
        print(f'  Mistake: "{mistake["said"]}" expected {mistake["expected"]}, got {mistake["got"]}')

    if report["provider"] == "fake":
        print("The fake LLM always says 'answer', so this result is not saved.")
        return
    RESULTS_DIR.mkdir(exist_ok=True)
    path = result_file(report)
    path.write_text(json.dumps(report, indent=2))
    print(f"Saved in {path}")


if __name__ == "__main__":
    main()