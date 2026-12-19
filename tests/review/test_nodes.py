import pytest


import app.review.nodes as review_nodes
from pydantic import ValidationError

from app.llm import LLMError, LLMUnavailableError
from app.review.nodes import (
    build_email_prompt,
    build_evaluation_prompt,
    build_report_prompt,
    evaluate_answer,
    evaluator_agent,
    email_writer,
    parse_email,
    parse_report,
    parse_score,
    report_writer,
)
from app.schemas import Answer, InterviewRecord, Question, Report, Score


def make_record() -> InterviewRecord:
    return InterviewRecord(
        id="review1",
        candidate_name="Sara Example",
        candidate_email="sara@example.com",
        deadline="2026-12-20T23:59",
        job_text="Build REST APIs with FastAPI.",
        cv_text="Built a delivery API with pytest.",
        questions=[
            Question(
                id=1,
                text="How do you test an external API?",
                skill="Testing",
                key_points=["Use pytest", "Use a fake", "Test failures"],
            ),
            Question(
                id=2,
                text="What does Docker do?",
                skill="Docker",
                key_points=["Consistent environment", "Basic Dockerfile"],
            ),
        ],
        answers=[
            Answer(
                question_id=1,
                text="I use pytest and replace the API with a fake.",
            ),
            Answer(
                question_id=1,
                text="I also test the error response.",
                follow_up=True,
                follow_up_question="What about failures?",
            ),
        ],
    )


def test_fake_llm_scores_one_question():
    state = make_record()
    question = state.questions[0]

    score = evaluate_answer(state, question, state.answers[:])

    assert score.question_id == 1
    assert score.score == 4
    assert "key points" in score.reason


def test_evaluator_scores_every_question_once():
    state = make_record()

    result = evaluator_agent(state)

    assert [score.question_id for score in result["scores"]] == [1, 2]
    assert [score.score for score in result["scores"]] == [4, 1]


def test_unanswered_question_is_one_without_call(monkeypatch):
    state = make_record()
    question = state.questions[1]

    def unexpected_call(*args, **kwargs):
        raise AssertionError("The LLM should not be called for an empty answer")

    monkeypatch.setattr(
        "app.review.nodes.ask_llm_json",
        unexpected_call,
    )

    score = evaluate_answer(state, question, [])

    assert score.question_id == 2
    assert score.score == 1
    assert score.reason == "No answer was provided."


def test_evaluation_prompt_contains_context_question_and_answers():
    state = make_record()
    question = state.questions[0]

    prompt = build_evaluation_prompt(state, question, state.answers[:])

    assert "Build REST APIs with FastAPI." in prompt
    assert "How do you test an external API?" in prompt
    assert "Use pytest" in prompt
    assert "I use pytest and replace the API with a fake." in prompt
    assert "I also test the error response." in prompt
    assert "What about failures?" in prompt


def test_parse_score_requires_valid_shape():
    assert parse_score(1, {"score": 5, "reason": "Complete"}).score == 5

    with pytest.raises(ValueError):
        parse_score(1, {"score": 9, "reason": "Too high"})

    with pytest.raises(ValueError):
        parse_score(1, {"score": 3, "reason": ""})

    with pytest.raises(ValueError):
        parse_score(1, ["not", "an", "object"])


def test_fake_llm_writes_report_from_scores():
    state = make_record()
    state.scores = [
        Score(
            question_id=1,
            score=4,
            reason="Uses pytest and a fake API, but does not name an assertion.",
        )
    ]

    result = report_writer(state)

    assert isinstance(result["report"], Report)
    assert result["report"].suggestion == "next round"
    assert result["report"].strengths
    assert result["report"].weak_points


def test_report_prompt_contains_job_and_score_evidence():
    state = make_record()
    state.scores = [
        Score(
            question_id=1,
            score=4,
            reason="Good testing explanation.",
        )
    ]

    prompt = build_report_prompt(state)

    assert "Build REST APIs with FastAPI." in prompt
    assert "Question 1: 4/5" in prompt
    assert "Good testing explanation." in prompt
    assert "How do you test an external API?" in prompt


def test_parse_report_requires_supported_shape():
    report = parse_report({
        "strengths": ["Clear REST knowledge"],
        "weak_points": ["Limited Docker experience"],
        "suggestion": "next round",
    })
    assert report.suggestion == "next round"

    with pytest.raises(ValueError):
        parse_report({
            "strengths": ["Clear REST knowledge"],
            "weak_points": ["Limited Docker experience"],
            "suggestion": "maybe",
        })

    with pytest.raises(ValueError):
        parse_report(["not", "an", "object"])


def test_fake_llm_writes_email_draft():
    state = make_record()
    state.report = Report(
        strengths=["Good testing habits"],
        weak_points=["Needs more Docker experience"],
        suggestion="next round",
    )

    result = email_writer(state)

    assert result["email"].subject
    assert "Dear" in result["email"].body
    assert result["email"].status == "draft"


def test_email_prompt_contains_candidate_and_report_context():
    state = make_record()
    state.report = Report(
        strengths=["Good testing habits"],
        weak_points=["Needs more Docker experience"],
        suggestion="next round",
    )

    prompt = build_email_prompt(state)

    assert "Sara Example" in prompt
    assert "Build REST APIs with FastAPI." in prompt
    assert "Good testing habits" in prompt
    assert "Needs more Docker experience" in prompt
    assert "next round" in prompt


def test_parse_email_always_returns_draft():
    email = parse_email({
        "subject": " Interview next steps ",
        "body": "Dear Sara,\n\nThank you.",
        "status": "sent",
    })
    assert email.subject == "Interview next steps"
    assert email.status == "draft"

    with pytest.raises(ValueError):
        parse_email({"subject": "", "body": "Dear Sara"})

    with pytest.raises(ValueError):
        parse_email(["not", "an", "object"])


def test_parse_email_rejects_placeholders():
    # the model sometimes signs with [Your Name], which must never reach a candidate
    with pytest.raises(ValueError):
        parse_email({
            "subject": "Interview next steps",
            "body": "Dear Sara,\n\nThank you.\n\nBest regards,\n[Your Name]",
        })


@pytest.mark.parametrize("node", [evaluator_agent, report_writer, email_writer])
def test_busy_ai_is_passed_on_without_retrying(node, monkeypatch):
    calls = []

    def busy(*args, **kwargs):
        calls.append(1)
        raise LLMUnavailableError("Groq rate limit reached")

    monkeypatch.setattr(review_nodes, "ask_llm_json", busy)
    with pytest.raises(LLMUnavailableError):
        node(make_record())
    assert len(calls) == 1
