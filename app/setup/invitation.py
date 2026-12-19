"""The invitation email: the candidate's link and deadline."""

from datetime import datetime

from app.mailer import send_email
from app.i18n import format_datetime
from app.schemas import InterviewRecord

SUBJECT = "Your interview invitation"

BODY = """Hello {name},

You're invited to a short voice interview for this role:
{job_title}

Open this link on a computer with a microphone and a camera:
{link}

Please finish before {deadline}.

An AI interviewer asks you a few questions out loud, and you answer by speaking,
up to 2 minutes for each answer. Press "Done answering" when you've finished.
Please find a quiet place before you start.

The link works for one interview only. If something goes wrong, reply to this email.

Good luck!
"""

ARABIC_SUBJECT = "دعوة لإجراء مقابلة"
ARABIC_BODY = """مرحبًا {name}،

ندعوك لإجراء مقابلة صوتية قصيرة لوظيفة:
{job_title}

افتح هذا الرابط على جهاز مزود بميكروفون وكاميرا:
{link}

يرجى إكمال المقابلة قبل {deadline}.

سيطرح عليك محاور ذكي بعض الأسئلة صوتيًا، وستجيب بالتحدث لمدة تصل إلى دقيقتين لكل إجابة.
اضغط «انتهيت من الإجابة» عند الانتهاء. يرجى اختيار مكان هادئ قبل البدء.

هذا الرابط صالح لمقابلة واحدة فقط. إذا واجهتك مشكلة، أجب عن هذه الرسالة.

بالتوفيق!
"""


class InvitationError(ValueError):
    """The invitation can't be sent for this interview."""


def check_can_invite(record: InterviewRecord) -> None:
    if record.status != "invited":
        raise InvitationError("This interview has already started, so the invitation can't be sent again.")
    if record.deadline <= datetime.now():
        raise InvitationError("The deadline has passed. Create a new interview with a later deadline.")


def invitation_text(record: InterviewRecord, link: str) -> str:
    body = ARABIC_BODY if record.language == "ar" else BODY
    deadline = (
        format_datetime(record.deadline, "ar")
        if record.language == "ar"
        else record.deadline.strftime("%A %d %B %Y, %H:%M")
    )
    return body.format(
        name=record.candidate_name,
        job_title=job_title(record.job_text, record.language),
        link=link,
        deadline=deadline,
    )


def send_invitation(record: InterviewRecord, link: str) -> None:
    check_can_invite(record)
    subject = ARABIC_SUBJECT if record.language == "ar" else SUBJECT
    send_email(record.candidate_email, subject, invitation_text(record, link))


def job_title(job_text: str, language: str = "en") -> str:
    # the first non-empty line of a job description is almost always the title
    for line in job_text.splitlines():
        if line.strip():
            return line.strip()[:120]
    return "الوظيفة المتاحة" if language == "ar" else "the open position"
