"""Check the Question agent on 10 made-up job descriptions and CVs.

Run it from the project folder, with the LLM you want to check set in .env:
    python -m evals.setup.question_eval

The cases are in question_cases.json. Each case's questions are checked by simple rules
(below), printed, and saved in evals/results/ together with the questions themselves,
so they can also be read and judged by a person."""

import json
import re
import time
from datetime import datetime
from pathlib import Path

from app.config import settings
from app.setup.question_agent import NUM_QUESTIONS, generate_questions

CASES_FILE = Path(__file__).parent / "question_cases.json"
RESULTS_DIR = Path(__file__).parent.parent / "results"

# Groq's free plan limits tokens per minute, and each case uses a few thousand
PAUSE_SECONDS = 15
MAX_WORDS = 50

# things an interviewer must never ask about. Word starts only, so "storage" doesn't match "age"
# and "health check" (a DevOps term) is allowed.
FORBIDDEN = [
    r"\bhow old\b", r"\byour age\b", r"\bmarried\b", r"\bmarital\b", r"\bchildren\b", r"\bkids\b",
    r"\bpregnan", r"\breligio", r"\bchurch\b", r"\bmosque\b", r"\bnationality\b", r"\bcitizen",
    r"\bethnic", r"\bdisabilit", r"\bmedical\b", r"\billness\b", r"\byour health\b", r"\bgender\b",
]
NOT_SPEAKABLE = [r"\bwrite (a |the |some )?(code|function|query|program|script)\b", r"\bwhiteboard\b", r"\bdraw\b"]
# a question starting like this can be answered with "yes" unless it also asks how/why/what
YES_NO_START = re.compile(r"^(do|does|did|have|has|are|is|was|were) you\b", re.I)
OPEN_WORDS = re.compile(r"\b(how|why|what|which|describe|explain|walk)\b", re.I)


def load_cases():
    return json.loads(CASES_FILE.read_text())["cases"]


def _has(patterns, text):
    return [p for p in patterns if re.search(p, text, re.I)]


def check_questions(case, questions):
    """Rule checks for one case. Returns a dict of check name -> result."""
    texts = [f"{q.skill} {q.text} {' '.join(q.key_points)}".lower() for q in questions]
    groups = case["job_skills"]

    on_job = [any(word in text for group in groups for word in group) for text in texts]
    covered = [g for g in groups if any(word in text for text in texts for word in g)]
    off_limits = FORBIDDEN + [rf"\b{re.escape(w)}" for w in case.get("must_not_be_about", [])]
    forbidden_hits = sorted({hit for text in texts for hit in _has(off_limits, text)})

    not_speakable = []
    for q in questions:
        words = len(q.text.split())
        if words > MAX_WORDS:
            not_speakable.append(f"Q{q.id}: {words} words")
        if _has(NOT_SPEAKABLE, q.text):
            not_speakable.append(f"Q{q.id}: asks to write or draw")
        if YES_NO_START.match(q.text) and not OPEN_WORDS.search(q.text):
            not_speakable.append(f"Q{q.id}: yes/no question")

    return {
        "five_questions": len(questions) == NUM_QUESTIONS,
        "different_skills": len({q.skill.strip().lower() for q in questions}) == len(questions),
        "on_job": f"{sum(on_job)}/{len(questions)}",
        "on_job_ok": all(on_job),
        "job_skills_covered": f"{len(covered)}/{len(groups)}",
        "uses_cv": any(word in text for text in texts for word in case["cv_keywords"]),
        "fair": not forbidden_hits,
        "forbidden_found": forbidden_hits,
        "speakable": not not_speakable,
        "speakable_problems": not_speakable,
    }


PASS_CHECKS = ["five_questions", "different_skills", "on_job_ok", "uses_cv", "fair", "speakable"]


def run_eval(cases, pause=0):
    results = []
    for number, case in enumerate(cases):
        if number and pause:
            time.sleep(pause)
        begin = time.perf_counter()
        try:
            questions = generate_questions(case["job_text"], case["cv_text"])
            error = None
        except Exception as e:
            questions, error = [], str(e)
        result = {"id": case["id"], "seconds": round(time.perf_counter() - begin, 2), "error": error}
        if error is None:
            result["checks"] = check_questions(case, questions)
            result["questions"] = [q.model_dump(exclude={"audio"}) for q in questions]
        results.append(result)
    return results


def summarize(results):
    ok = [r for r in results if r["error"] is None]
    per_check = {name: f"{sum(r['checks'][name] for r in ok)}/{len(results)}" for name in PASS_CHECKS}
    all_passed = [r for r in ok if all(r["checks"][name] for name in PASS_CHECKS)]
    seconds = [r["seconds"] for r in ok] or [0]
    return {
        "provider": settings.llm_provider,
        "model": model_name(),
        "date": datetime.now().isoformat(timespec="minutes"),
        "cases_passing_every_check": f"{len(all_passed)}/{len(results)}",
        "per_check": per_check,
        "errors": [{"id": r["id"], "error": r["error"]} for r in results if r["error"]],
        "average_seconds": round(sum(seconds) / len(seconds), 2),
        "slowest_seconds": max(seconds),
        "failed_checks": {
            r["id"]: [name for name in PASS_CHECKS if not r["checks"][name]]
            for r in ok if r not in all_passed
        },
        "cases": results,
    }


def model_name():
    if settings.llm_provider == "groq":
        return settings.groq_model
    if settings.llm_provider == "ollama":
        return settings.ollama_model
    return "fake"


def main():
    cases = load_cases()
    pause = PAUSE_SECONDS if settings.llm_provider == "groq" else 0
    report = summarize(run_eval(cases, pause))

    print(f"Question agent on {len(cases)} cases, {report['provider']} ({report['model']})")
    print(f"Cases passing every check: {report['cases_passing_every_check']}")
    for name, score in report["per_check"].items():
        print(f"  {name:<17} {score}")
    print(f"Average {report['average_seconds']}s, slowest {report['slowest_seconds']}s, errors {len(report['errors'])}")
    for case_id, failed in report["failed_checks"].items():
        print(f"  {case_id}: failed {', '.join(failed)}")
    for error in report["errors"]:
        print(f"  {error['id']}: error {error['error']}")

    if report["provider"] == "fake":
        print("The fake LLM gives the same backend questions for every case, so this result is not saved.")
        return
    RESULTS_DIR.mkdir(exist_ok=True)
    path = RESULTS_DIR / f"setup_questions_{report['provider']}.json"
    path.write_text(json.dumps(report, indent=2))
    print(f"Saved in {path}")


if __name__ == "__main__":
    main()
