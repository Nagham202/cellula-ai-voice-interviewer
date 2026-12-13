"""Closing an interview the candidate started but never finished."""

from datetime import datetime

from app.schemas import InterviewRecord


class CloseError(ValueError):
    """The interview can't be closed now; the message says why."""


def check_can_close(record: InterviewRecord, now: datetime | None = None) -> None:
    if record.status != "in_progress":
        raise CloseError("Only an interview that was started and not finished can be closed.")
    # before the deadline the candidate may still come back and continue where they stopped
    if record.deadline > (now or datetime.now()):
        raise CloseError("The candidate can still finish until the deadline. Close it after that.")


def answered_count(record: InterviewRecord) -> int:
    """Main questions with a real answer (follow-ups not counted)."""
    return len({a.question_id for a in record.answers if a.text.strip() and not a.follow_up})
