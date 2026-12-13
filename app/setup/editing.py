"""The recruiter's changes to the generated questions: edit, add or remove."""

from app.schemas import InterviewRecord, Question

MIN_QUESTIONS = 3  # fewer gives the Evaluator too little to score
MAX_QUESTIONS = 8  # each question takes 2-3 minutes with its follow-up
MAX_KEY_POINTS = 6
MAX_TEXT = 600


class EditError(ValueError):
    """The edited questions can't be saved; the message says what to fix."""


def check_can_edit(record: InterviewRecord) -> None:
    # the interview follows the questions by position, so they're fixed once it starts
    if record.status != "invited":
        raise EditError("The interview has already started, so the questions can't be changed.")


def build_questions(skills: list[str], texts: list[str], key_points: list[str]) -> list[Question]:
    """Turn the edit form into clean questions, numbered 1, 2, 3... in the order shown."""
    rows = [
        (skill.strip(), text.strip(), [p.strip(" -•\t") for p in points.splitlines() if p.strip(" -•\t")])
        for skill, text, points in zip(skills, texts, key_points, strict=True)
    ]
    # a card left completely empty (for example an added one) is simply skipped
    rows = [row for row in rows if any([row[0], row[1], row[2]])]

    if not MIN_QUESTIONS <= len(rows) <= MAX_QUESTIONS:
        raise EditError(f"Keep between {MIN_QUESTIONS} and {MAX_QUESTIONS} questions (now {len(rows)}).")

    questions = []
    for number, (skill, text, points) in enumerate(rows, start=1):
        if not text:
            raise EditError(f"Question {number} has no text.")
        if len(text) > MAX_TEXT:
            raise EditError(f"Question {number} is too long. Keep it under {MAX_TEXT} characters, so it can be said out loud.")
        if not skill:
            raise EditError(f"Question {number} needs a skill, like Python or Communication.")
        if not points:
            raise EditError(f"Question {number} needs at least one key point. The Evaluator scores the answer against them.")
        if len(points) > MAX_KEY_POINTS:
            raise EditError(f"Question {number} has more than {MAX_KEY_POINTS} key points.")
        questions.append(Question(id=number, skill=skill, text=text, key_points=points))
    return questions
