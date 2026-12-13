"""The invitation email: the candidate's link and deadline."""

from datetime import datetime

from app.mailer import send_email
from app.schemas import InterviewRecord

SUBJECT = "Your interview invitation"

BODY = """Hello {name},

You're invited to a short voice interview for this role:
{job_title}

Open this link on a computer with a microphone and a camera:
{link}

Please finish before {deadline}.

An AI interviewer asks you {count} questions out loud, and you answer by speaking,
up to 2 minutes for each answer. Press "Done answering" when you've finished.
Please find a quiet place before you start.

The link works for one interview only. If something goes wrong, reply to this email.

Good luck!
"""


class InvitationError(ValueError):
    """The invitation can't be sent for this interview."""


def check_can_invite(record: InterviewRecord) -> None:
    if record.status != "invited":
        raise InvitationError("This interview has already started, so the invitation can't be sent again.")
    if record.deadline <= datetime.now():
        raise InvitationError("The deadline has passed. Create a new interview with a later deadline.")


def invitation_text(record: InterviewRecord, link: str) -> str:
    return BODY.format(
        name=record.candidate_name,
        job_title=_job_title(record.job_text),
        link=link,
        deadline=record.deadline.strftime("%A %d %B %Y, %H:%M"),
        count=len(record.questions),
    )


def send_invitation(record: InterviewRecord, link: str) -> None:
    check_can_invite(record)
    send_email(record.candidate_email, SUBJECT, invitation_text(record, link))


def _job_title(job_text: str) -> str:
    # the first non-empty line of a job description is almost always the title
    for line in job_text.splitlines():
        if line.strip():
            return line.strip()[:120]
    return "the open position"
