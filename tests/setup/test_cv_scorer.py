import pytest

from app import llm, store
from app.graph import GRAPHS
from app.schemas import InterviewRecord
from app.setup import cv_scorer
from app.setup import nodes


def record() -> InterviewRecord:
    return InterviewRecord(
        id="cv1", candidate_name="Sara Example", candidate_email="sara@example.com",
        deadline="2026-12-20T23:59", job_text="Python developer", cv_text="2 years Python",
    )


def test_fake_llm_gives_a_valid_cv_score():
    result = cv_scorer.score_cv("job", "cv")
    assert 0 <= result.score <= 100
    assert result.matched_skills and result.reason


def test_arabic_cv_score_uses_arabic_fake_reply():
    result = cv_scorer.score_cv("job", "cv", language="ar")
    assert "السيرة" in result.reason
    assert result.matched_skills[0] == "بايثون"


def test_prompt_contains_job_and_cv_and_is_cut():
    prompt = cv_scorer.build_prompt("JOB: FastAPI", "CV: delivery API")
    assert "JOB: FastAPI" in prompt and "CV: delivery API" in prompt
    assert len(cv_scorer.build_prompt("j" * 50_000, "c" * 50_000)) < 2 * cv_scorer.MAX_DOC_CHARS + 500


def test_rules_tell_the_model_to_ignore_personal_details():
    for word in ("age", "gender", "nationality", "gaps"):
        assert word in cv_scorer.SYSTEM_PROMPT


def test_parse_cleans_and_limits_skill_lists():
    result = cv_scorer.parse_cv_score({
        "score": "3", "matched_skills": [" Python ", "", *"abcdefgh"],
        "missing_skills": "Docker", "reason": " ok ",
    })
    assert result.score == 3
    assert result.matched_skills[0] == "Python" and len(result.matched_skills) == 6
    assert result.missing_skills == []
    assert result.reason == "ok"


@pytest.mark.parametrize("bad", [
    {"score": 101, "reason": "too high"},
    {"score": -5, "reason": "too low"},
    {"score": "great", "reason": "not a number"},
    {"score": 3, "reason": "  "},
    ["not", "an", "object"],
])
def test_parse_rejects_unusable_replies(bad):
    with pytest.raises(ValueError):
        cv_scorer.parse_cv_score(bad)


def test_bad_reply_is_retried_once(monkeypatch):
    replies = iter([{"score": 140, "reason": "x"}, {"score": 35, "reason": "few skills"}])
    prompts = []

    def fake_llm(prompt, task, system):
        prompts.append(prompt)
        return next(replies)

    monkeypatch.setattr(cv_scorer, "ask_llm_json", fake_llm)
    assert cv_scorer.score_cv("job", "cv").score == 35
    assert "last reply had a problem" in prompts[1]


def test_failed_cv_score_does_not_stop_setup(monkeypatch):
    def broken(*args, **kwargs):
        raise llm.LLMError("no valid JSON")

    monkeypatch.setattr(cv_scorer, "ask_llm_json", broken)
    assert nodes.cv_scorer(record()) == {"cv_score": None}


def test_setup_graph_writes_questions_and_cv_score():
    result = GRAPHS["setup"].invoke(record())
    assert len(result["questions"]) == 5
    assert result["cv_score"].score == 80
