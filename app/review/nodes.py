"""Review-stage LangGraph nodes."""

import logging

import re

from pydantic import ValidationError

from app.llm import LLMError, LLMUnavailableError, ask_llm_json
from app.schemas import Email, InterviewRecord, Report, Score

log = logging.getLogger(__name__)

EVALUATOR_SYSTEM_PROMPT = """You are an experienced technical interviewer.

Score the candidate's answer against the question and its key points.
Use only the candidate's answer and the supplied job/CV context.
Do not infer facts that are not in the answer.
Score 1 for no meaningful answer, 2 for little understanding, 3 for a partial
answer, 4 for a mostly complete answer, and 5 for a complete, accurate answer.

Reply with JSON only:
{"score": 4, "reason": "A short explanation based on the answer."}
"""

REPORT_SYSTEM_PROMPT = """You are an experienced technical interviewer writing a short
internal hiring report.

Use the candidate's scores and reasons only. Explain clear strengths and weaknesses,
and make a fair recommendation:
- "next round" when the overall evidence supports continuing
- "reject" when the overall evidence does not support continuing

Reply with JSON only:
{"strengths": ["strength"], "weak_points": ["weak point"], "suggestion": "next round"}
"""

EMAIL_SYSTEM_PROMPT = """You are a professional recruiter writing a candidate email.

Use only the candidate name, job context, and report.
Do not reveal scores or detailed hiring reasons.
The email must be positive and neutral, not a final hiring decision.
Write the draft as if a next step or review is possible.
Sign it as "The Hiring Team". Never leave placeholders such as [Your Name].
Reply with JSON only:
{"subject": "Interview next steps", "body": "Dear Candidate,\\n\\n..."}
"""


def build_evaluation_prompt(
    state: InterviewRecord,
    question,
    answer_entries,
) -> str:
    """Build the text sent to the LLM for one interview question."""
    key_points = "\n".join(f"- {point}" for point in question.key_points)
    answers = []
    for entry in answer_entries:
        label = "Follow-up answer" if entry.follow_up else "Main answer"
        text = entry.text.strip() or "[No answer provided]"
        answers.append(f"{label}: {text}")
        if entry.follow_up_question:
            answers[-1] += f"\nFollow-up question: {entry.follow_up_question}"

    return (
        "<job_description>\n"
        f"{state.job_text[:6000]}\n"
        "</job_description>\n\n"
        "<cv>\n"
        f"{state.cv_text[:6000]}\n"
        "</cv>\n\n"
        "<question>\n"
        f"Skill: {question.skill}\n"
        f"Text: {question.text}\n"
        "Key points:\n"
        f"{key_points}\n"
        "</question>\n\n"
        "<candidate_answers>\n"
        f"{chr(10).join(answers) if answers else '[No answer provided]'}\n"
        "</candidate_answers>\n\n"
        "Score this candidate's answer now."
    )


def parse_score(question_id: int, data) -> Score:
    """Validate the LLM reply and attach the known question ID."""
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")
    reason = data.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError("reason must be a non-empty string")

    try:
        return Score.model_validate({
            "question_id": question_id,
            "score": data.get("score"),
            "reason": data.get("reason"),
        })
    except ValidationError as error:
        raise ValueError(str(error)) from error


def evaluate_answer(
    state: InterviewRecord,
    question,
    answer_entries,
) -> Score:
    """Ask the LLM to score one question and its main/follow-up answers."""
    meaningful_entries = [
        entry for entry in answer_entries if entry.text.strip()
    ]
    if not meaningful_entries:
        return Score(
            question_id=question.id,
            score=1,
            reason="لم يتم تقديم إجابة." if state.language == "ar" else "No answer was provided.",
        )

    prompt = build_evaluation_prompt(state, question, answer_entries)
    system = EVALUATOR_SYSTEM_PROMPT
    if state.language == "ar":
        system += "\n<output_language>ar</output_language>\nWrite the score reason in clear Modern Standard Arabic. Keep the score as an integer from 1 to 5."
    for attempt in (1, 2):
        try:
            data = ask_llm_json(
                prompt,
                task="score",
                system=system,
            )
            return parse_score(question.id, data)
        except LLMUnavailableError:
            # asking again straight away can't help, and the recruiter should see "busy"
            raise
        except (LLMError, ValueError, ValidationError) as error:
            log.warning(
                "Evaluator attempt %d gave unusable score for question %d: %s",
                attempt,
                question.id,
                error,
            )
            prompt += (
                "\n\nYour last reply was unusable: "
                f"{error}. Follow the JSON shape exactly."
            )

    raise LLMError(
        f"The Evaluator could not produce a valid score for question {question.id}"
    )


def evaluator_agent(state: InterviewRecord) -> dict:
    """Score every interview question once, combining all of its answer entries."""
    answers_by_question = {}
    for answer in state.answers:
        answers_by_question.setdefault(answer.question_id, []).append(answer)

    scores = []
    for question in state.questions:
        scores.append(evaluate_answer(
            state,
            question,
            answers_by_question.get(question.id, []),
        ))
    return {"scores": scores}


def build_report_prompt(state: InterviewRecord) -> str:
    """Build the evidence summary sent to the report-writing agent."""
    question_texts = {question.id: question.text for question in state.questions}
    score_lines = [
        (
            f"- Question {score.question_id}: {score.score}/5. "
            f"{score.reason}"
            f" Question: {question_texts.get(score.question_id, 'Unknown question')}"
        )
        for score in state.scores
    ]
    return (
        "<job_description>\n"
        f"{state.job_text[:6000]}\n"
        "</job_description>\n\n"
        "<candidate_scores>\n"
        f"{chr(10).join(score_lines) if score_lines else '[No scores available]'}\n"
        "</candidate_scores>\n\n"
        "Write the internal report now."
    )


def parse_report(data) -> Report:
    """Validate and normalize a report returned by the LLM."""
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")

    suggestion = data.get("suggestion")
    if suggestion not in ("next round", "reject"):
        raise ValueError("suggestion must be 'next round' or 'reject'")

    try:
        return Report.model_validate(data)
    except ValidationError as error:
        raise ValueError(str(error)) from error


def report_writer(state: InterviewRecord) -> dict:
    """Write a validated internal report from the evaluator's scores."""
    prompt = build_report_prompt(state)
    system = REPORT_SYSTEM_PROMPT
    if state.language == "ar":
        system += (
            "\n<output_language>ar</output_language>"
            "\nWrite strengths and weak points in clear Modern Standard Arabic. "
            "The suggestion must still be exactly 'next round' or 'reject'."
        )
    for attempt in (1, 2):
        try:
            data = ask_llm_json(
                prompt,
                task="report",
                system=system,
            )
            return {"report": parse_report(data)}
        except LLMUnavailableError:
            # asking again straight away can't help, and the recruiter should see "busy"
            raise
        except (LLMError, ValueError, ValidationError) as error:
            log.warning(
                "Report writer attempt %d gave an unusable report: %s",
                attempt,
                error,
            )
            prompt += (
                "\n\nYour last reply was unusable: "
                f"{error}. Follow the JSON shape exactly."
            )

    raise LLMError("The Report writer could not produce a valid report")


def build_email_prompt(state: InterviewRecord) -> str:
    """Build the candidate email prompt from report data."""
    report = state.report
    if report is None:
        return (
            f"<candidate_name>\n{state.candidate_name}\n</candidate_name>\n\n"
            "<job_description>\n"
            f"{state.job_text[:6000]}\n"
            "</job_description>\n\n"
            "<report>\nNo report is available.\n</report>\n\n"
            "Write the candidate email draft now."
        )

    strengths = "\n".join(f"- {item}" for item in report.strengths)
    weak_points = "\n".join(f"- {item}" for item in report.weak_points)
    return (
        f"<candidate_name>\n{state.candidate_name}\n</candidate_name>\n\n"
        "<job_description>\n"
        f"{state.job_text[:6000]}\n"
        "</job_description>\n\n"
        "<report>\n"
        f"Strengths:\n{strengths or '- None listed'}\n"
        f"Weak points:\n{weak_points or '- None listed'}\n"
        f"Suggestion: {report.suggestion}\n"
        "</report>\n\n"
        "Write the candidate email draft now."
    )


# text in square brackets, such as [Your Name], that the model meant someone to fill in
PLACEHOLDER = re.compile(r"\[[^\]]+\]")


def parse_email(data) -> Email:
    """Validate an email reply and force it to remain a recruiter draft."""
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")

    subject = data.get("subject")
    body = data.get("body")
    if not isinstance(subject, str) or not subject.strip():
        raise ValueError("subject must be a non-empty string")
    if not isinstance(body, str) or not body.strip():
        raise ValueError("body must be a non-empty string")
    if PLACEHOLDER.search(subject) or PLACEHOLDER.search(body):
        raise ValueError('the email has a placeholder in square brackets; sign it as "The Hiring Team"')

    try:
        return Email.model_validate({
            "subject": subject.strip(),
            "body": body.strip(),
            "status": "draft",
        })
    except ValidationError as error:
        raise ValueError(str(error)) from error


def email_writer(state: InterviewRecord) -> dict:
    """Write a recruiter-reviewable candidate email draft."""
    prompt = build_email_prompt(state)
    system = EMAIL_SYSTEM_PROMPT
    if state.language == "ar":
        system = system.replace('"The Hiring Team"', '"فريق التوظيف"')
        system += "\n<output_language>ar</output_language>\nWrite the subject and body in clear Modern Standard Arabic."
    for attempt in (1, 2):
        try:
            data = ask_llm_json(
                prompt,
                task="email",
                system=system,
            )
            return {"email": parse_email(data)}
        except LLMUnavailableError:
            # asking again straight away can't help, and the recruiter should see "busy"
            raise
        except (LLMError, ValueError, ValidationError) as error:
            log.warning(
                "Email writer attempt %d gave an unusable email: %s",
                attempt,
                error,
            )
            prompt += (
                "\n\nYour last reply was unusable: "
                f"{error}. Follow the JSON shape exactly."
            )

    raise LLMError("The Email writer could not produce a valid draft")
