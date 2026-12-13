"""The recruiter's list of interviews: filters, search and what needs attention."""

from datetime import datetime

from app.schemas import InterviewRecord
from app.setup.invitation import job_title

STATUSES = ["invited", "in_progress", "done", "sent"]


def attention(record: InterviewRecord, now: datetime) -> str | None:
    """A short warning when the recruiter should do something about this interview."""
    if record.deadline > now:
        return None
    if record.status == "invited":
        return "Link expired"
    if record.status == "in_progress":
        return "Not finished"
    return None


def list_rows(records: list[InterviewRecord], status: str = "", query: str = "", now: datetime | None = None):
    """Rows for the page, newest first, plus how many interviews have each status."""
    now = now or datetime.now()
    counts = {s: 0 for s in STATUSES}
    for record in records:
        counts[record.status] += 1
    counts["all"] = len(records)

    words = query.lower().split()
    rows = []
    for record in reversed(records):
        title = job_title(record.job_text)
        if status in STATUSES and record.status != status:
            continue
        searchable = f"{record.candidate_name} {record.candidate_email} {title}".lower()
        if not all(word in searchable for word in words):
            continue
        rows.append({
            "id": record.id,
            "name": record.candidate_name,
            "email": record.candidate_email,
            "job": title,
            "deadline": record.deadline,
            "status": record.status,
            "questions": len(record.questions),
            "attention": attention(record, now),
        })
    return rows, counts
