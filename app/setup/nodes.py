import logging

from app.llm import LLMError
from app.schemas import InterviewRecord
from app.setup.cv_scorer import score_cv
from app.setup.question_agent import generate_questions

log = logging.getLogger(__name__)


def question_agent(state: InterviewRecord) -> dict:
    return {"questions": generate_questions(state.job_text, state.cv_text, state.language)}


def cv_scorer(state: InterviewRecord) -> dict:
    # the questions matter more, so a failed CV score shouldn't stop the interview
    try:
        return {"cv_score": score_cv(state.job_text, state.cv_text, state.language)}
    except LLMError as e:
        log.warning("CV scorer failed, saving the interview without a CV score: %s", e)
        return {"cv_score": None}
