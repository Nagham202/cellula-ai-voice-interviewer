import logging

from pydantic import ValidationError

from app.llm import LLMError, ask_llm_json
from app.schemas import CvScore

log = logging.getLogger(__name__)

MAX_DOC_CHARS = 6000

SYSTEM_PROMPT = """You are an experienced recruiter checking how well a CV fits a job before an interview.

Rules:
- Judge only job-related skills, tools, experience and projects.
- Ignore name, age, gender, nationality, religion, photo, address and gaps between jobs.
  They must not change the score.
- Score from 0 to 100:
  0-20 = almost none of the main skills, 21-40 = few of them, 41-60 = about half,
  61-80 = most of them, 81-100 = all main skills with clear experience.
- matched_skills: main skills from the job that the CV clearly shows.
- missing_skills: main skills from the job that the CV does not show.
- Keep each skill short (1-4 words), at most 6 in each list.
- reason: 1 or 2 plain sentences a recruiter can read quickly.

Reply with JSON only, in exactly this shape:
{"score": 75, "matched_skills": ["Python"], "missing_skills": ["Docker"], "reason": "..."}"""


def build_prompt(job_text: str, cv_text: str) -> str:
    return (
        f"<job_description>\n{job_text[:MAX_DOC_CHARS]}\n</job_description>\n\n"
        f"<cv>\n{cv_text[:MAX_DOC_CHARS]}\n</cv>\n\n"
        "Score how well this CV fits the job now."
    )


def _skills(value) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(skill).strip() for skill in value if str(skill).strip()][:6]


def parse_cv_score(data) -> CvScore:
    """Turn the model's JSON into a clean CvScore, or raise ValueError."""
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")
    try:
        score = int(data.get("score"))
    except (TypeError, ValueError):
        raise ValueError("score must be a number from 0 to 100")
    reason = str(data.get("reason", "")).strip()
    if not reason:
        raise ValueError("reason is empty")
    try:
        return CvScore(
            score=score,
            matched_skills=_skills(data.get("matched_skills")),
            missing_skills=_skills(data.get("missing_skills")),
            reason=reason,
        )
    except ValidationError as e:
        raise ValueError(str(e)) from e


def score_cv(job_text: str, cv_text: str, language: str = "en") -> CvScore:
    prompt = build_prompt(job_text, cv_text)
    system = SYSTEM_PROMPT
    if language == "ar":
        system += (
            "\n<output_language>ar</output_language>"
            "\nWrite the reason, matched skills, and missing skills in clear Modern Standard Arabic. "
            "Keep technical names and tools in their commonly used form. "
            "Return the same JSON structure."
        )
    for attempt in (1, 2):
        data = ask_llm_json(prompt, task="cv_score", system=system)
        try:
            return parse_cv_score(data)
        except ValueError as e:
            log.warning("CV scorer attempt %d gave an unusable score: %s", attempt, e)
            prompt += f"\n\nYour last reply had a problem: {e}. Follow the rules and the JSON shape exactly."
    raise LLMError("The CV scorer could not produce a valid score")
