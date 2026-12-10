"""Fake nodes from the skeleton. Replace them with the real ones."""

import json
from pathlib import Path

from app.schemas import InterviewRecord

SAMPLE = Path(__file__).parent.parent.parent / "samples" / "record_after_interview.json"


def speak_questions(state: InterviewRecord) -> dict:
    questions = [
        q.model_copy(update={"audio": f"media/{state.id}_q{q.id}.wav"})
        for q in state.questions
    ]
    return {"questions": questions, "status": "in_progress"}


def transcribe_answers(state: InterviewRecord) -> dict:
    return {"answers": json.loads(SAMPLE.read_text())["answers"]}


def interviewer_agent(state: InterviewRecord) -> dict:
    return {"status": "done"}
