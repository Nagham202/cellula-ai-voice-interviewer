import logging

from pydantic import ValidationError

from app.llm import LLMError, ask_llm_json
from app.schemas import Question

log = logging.getLogger(__name__)

NUM_QUESTIONS = 5
MAX_DOC_CHARS = 6000  # keeps long CVs from filling the model's context

SYSTEM_PROMPT = """You are an experienced technical interviewer preparing a short voice interview.

Rules:
- Write exactly 5 questions, each about a different main skill from the job description.
- Use the CV to make questions personal where it fits (e.g. ask about a project the
  candidate mentions), but every question must still test a skill the job needs.
- The candidate answers out loud in 1-2 minutes, so ask open questions that can be
  answered by speaking: no code writing, no yes/no questions, no multi-part lists.
- For each question, give 3 or 4 key points: short, concrete things a strong answer covers.
  They are used later to score the answer, so make them specific and checkable.
- Never ask about age, family, religion, health, nationality or anything not related to the job.

Reply with JSON only, in exactly this shape:
{"questions": [
  {"skill": "Python", "text": "the question", "key_points": ["point 1", "point 2", "point 3"]}
]}"""


def build_prompt(job_text: str, cv_text: str) -> str:
    return (
        f"<job_description>\n{job_text[:MAX_DOC_CHARS]}\n</job_description>\n\n"
        f"<cv>\n{cv_text[:MAX_DOC_CHARS]}\n</cv>\n\n"
        "Write the 5 interview questions now."
    )


def parse_questions(data, language: str = "en") -> list[Question]:
    """Turn the model's JSON into exactly 5 clean questions, or raise ValueError."""
    items = data.get("questions") if isinstance(data, dict) else data
    if not isinstance(items, list):
        raise ValueError('expected {"questions": [...]}')
    if len(items) < NUM_QUESTIONS:
        raise ValueError(f"expected {NUM_QUESTIONS} questions, got {len(items)}")

    questions = []
    for number, item in enumerate(items[:NUM_QUESTIONS], start=1):
        if not isinstance(item, dict):
            raise ValueError(f"question {number} is not an object")
        key_points = [p.strip() for p in item.get("key_points", []) if str(p).strip()]
        if len(key_points) < 3:
            raise ValueError(f"question {number} has fewer than 3 key points")
        # we set the ids ourselves instead of trusting the model's numbering
        questions.append(Question(
            id=number,
            skill=str(item.get("skill", "")).strip() or ("عام" if language == "ar" else "General"),
            text=str(item.get("text", "")).strip(),
            key_points=key_points[:4],
        ))
        if not questions[-1].text:
            raise ValueError(f"question {number} has no text")
    return questions


def generate_questions(job_text: str, cv_text: str, language: str = "en") -> list[Question]:
    prompt = build_prompt(job_text, cv_text)
    system = SYSTEM_PROMPT
    if language == "ar":
        system += (
            "\n<output_language>ar</output_language>"
            "\nWrite every question, skill name, and key point in clear Modern Standard Arabic. "
            "Keep technical names and tools in their commonly used form. "
            "Return the same JSON structure and exactly five questions."
        )
    for attempt in (1, 2):
        data = ask_llm_json(prompt, task="questions", system=system)
        try:
            return parse_questions(data, language)
        except (ValueError, ValidationError) as e:
            log.warning("Question agent attempt %d gave unusable questions: %s", attempt, e)
            prompt += f"\n\nYour last reply had a problem: {e}. Follow the rules and the JSON shape exactly."
    raise LLMError("The Question agent could not produce 5 valid questions")
