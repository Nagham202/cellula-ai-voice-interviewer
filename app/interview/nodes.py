"""The interview graph's nodes: speak_questions -> transcribe_answers -> interviewer_agent.

The live interview runs turn by turn in routes.py, because a graph runs in one go
and cannot wait for the candidate to answer. This graph runs after the interview,
and makes sure the record is complete for the Review stage."""
from pathlib import Path

from app.config import settings
from app.interview.stt import transcribe
from app.interview.tts import speak
from app.schemas import Answer, InterviewRecord


def media_file(address):
    """Where a web address like media/answers/a1_t3.webm is on disk."""
    return Path(settings.media_dir) / address.removeprefix("media/")


def speak_questions(state: InterviewRecord) -> dict:
    """Every question gets its own audio, so it can be played again on the review page."""
    questions = []
    for question in state.questions:
        if not question.audio:
            question = question.model_copy(update={"audio": speak(question.text, state.voice, state.language)})
        questions.append(question)
    return {"questions": questions}


def transcribe_answers(state: InterviewRecord) -> dict:
    """A safety net: an answer that has a recording but no text is turned into text."""
    question_texts = {question.id: question.text for question in state.questions}
    answers = []
    for answer in state.answers:
        if answer.media and not answer.text and media_file(answer.media).exists():
            asked = answer.follow_up_question or question_texts[answer.question_id]
            answer = answer.model_copy(update={"text": transcribe(media_file(answer.media), asked, state.language)})
        answers.append(answer)
    return {"answers": answers}


def interviewer_agent(state: InterviewRecord) -> dict:
    """Close the interview: a question with no answer gets an empty one, and the status becomes done.
    This matters when the candidate closed the page without pressing End interview."""
    answered = {answer.question_id for answer in state.answers}
    answers = list(state.answers)
    for question in state.questions:
        if question.id not in answered:
            answers.append(Answer(question_id=question.id, text=""))
    return {"answers": answers, "status": "done"}