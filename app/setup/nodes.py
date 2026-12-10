from app.llm import ask_llm_json
from app.schemas import InterviewRecord


def question_agent(state: InterviewRecord) -> dict:
    # TODO (Day 2): build the real prompt from job_text and cv_text
    questions = ask_llm_json("TODO", task="questions")
    return {"questions": questions}
