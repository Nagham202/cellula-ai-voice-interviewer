from app.schemas import InterviewRecord
from app.setup.question_agent import generate_questions


def question_agent(state: InterviewRecord) -> dict:
    return {"questions": generate_questions(state.job_text, state.cv_text)}
