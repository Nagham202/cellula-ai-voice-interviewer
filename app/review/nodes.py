"""Fake nodes from the skeleton. Replace them with the real ones."""

import json
from pathlib import Path

from app.schemas import InterviewRecord

SAMPLE = Path(__file__).parent.parent.parent / "samples" / "record_after_review.json"


def _sample() -> dict:
    return json.loads(SAMPLE.read_text())


def evaluator_agent(state: InterviewRecord) -> dict:
    return {"scores": _sample()["scores"]}


def report_writer(state: InterviewRecord) -> dict:
    return {"report": _sample()["report"]}


def email_writer(state: InterviewRecord) -> dict:
    # draft only; it's sent after the recruiter approves it
    return {"email": _sample()["email"]}
