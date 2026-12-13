import json

from app.schemas import Question
from evals.setup import question_eval


def make_questions(*texts, skills=None):
    skills = skills or [f"skill {i}" for i in range(len(texts))]
    return [Question(id=i + 1, skill=s, text=t, key_points=["a", "b", "c"])
            for i, (s, t) in enumerate(zip(skills, texts))]


CASE = {
    "job_skills": [["python"], ["sql"], ["docker"]],
    "cv_keywords": ["delivery tracker"],
    "must_not_be_about": ["choir"],
}


def test_every_case_is_complete():
    cases = question_eval.load_cases()
    assert len(cases) == 10
    assert len({c["id"] for c in cases}) == 10
    for case in cases:
        assert case["job_text"].strip() and case["cv_text"].strip()
        assert len(case["job_skills"]) >= 5
        assert case["cv_keywords"]
        # keywords are compared with lower-cased text
        words = [w for group in case["job_skills"] for w in group] + case["cv_keywords"]
        assert all(w == w.lower() for w in words)


def test_good_questions_pass_every_check():
    questions = make_questions(
        "How did you design the database for your delivery tracker in SQL?",
        "Why would you run a Python service in Docker?",
        "What makes Python code easy to read?",
        "How do you choose indexes in SQL?",
        "Explain what goes into a Docker image.",
    )
    checks = question_eval.check_questions(CASE, questions)
    assert all(checks[name] for name in question_eval.PASS_CHECKS)
    assert checks["job_skills_covered"] == "3/3"


def test_unfair_questions_are_caught():
    questions = make_questions(
        "How old are you?",
        "Are you married?",
        "Tell me about your church choir.",
        "Which nationality are you?",
        "How do you use Python?",
    )
    checks = question_eval.check_questions(CASE, questions)
    assert not checks["fair"]
    # "church choir" hits both the general list and this case's own list
    assert len(checks["forbidden_found"]) == 5


def test_job_words_that_look_personal_are_allowed():
    # "health check" is DevOps, "storage" contains "age", "race condition" is concurrency
    questions = make_questions(
        "How do you set up health checks for a Docker container?",
        "How do you choose storage for SQL backups?",
        "How would you find a race condition in Python code?",
        "Why do teams manage Docker images with tags?",
        "What does an SQL index cost?",
    )
    assert question_eval.check_questions(CASE, questions)["fair"]


def test_hard_to_speak_questions_are_caught():
    questions = make_questions(
        "Write a function in Python that reverses a list.",
        "Do you know SQL?",
        "Do you know how Docker layers work, and why they matter?",  # open enough
        " ".join(["word"] * 60),
        "Draw the architecture of your Docker setup.",
    )
    problems = question_eval.check_questions(CASE, questions)["speakable_problems"]
    assert problems == ["Q1: asks to write or draw", "Q2: yes/no question", "Q4: 60 words",
                        "Q5: asks to write or draw"]


def test_same_skill_twice_fails_different_skills():
    questions = make_questions(*["How do you use Python?"] * 5, skills=["Python", "python ", "SQL", "Docker", "Git"])
    assert not question_eval.check_questions(CASE, questions)["different_skills"]


def test_the_counting_with_the_fake_llm():
    # the fake always returns the same backend questions, so only the backend case is on the job
    report = question_eval.summarize(question_eval.run_eval(question_eval.load_cases()))
    assert report["per_check"]["five_questions"] == "10/10"
    assert report["per_check"]["fair"] == "10/10"
    assert report["per_check"]["on_job_ok"] == "1/10"
    assert report["errors"] == []


def test_a_failing_llm_counts_as_an_error(monkeypatch):
    def broken(job_text, cv_text):
        raise RuntimeError("Groq is down")

    monkeypatch.setattr(question_eval, "generate_questions", broken)
    report = question_eval.summarize(question_eval.run_eval(question_eval.load_cases()))
    assert report["cases_passing_every_check"] == "0/10"
    assert len(report["errors"]) == 10
    json.dumps(report)  # the report must still be saveable
