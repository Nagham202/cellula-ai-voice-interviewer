"""Sends email through the SMTP server in .env. Used by Setup (invitations) and Review (feedback)."""

import logging
import smtplib
import socket
from email.message import EmailMessage

from app.config import settings

log = logging.getLogger(__name__)

SMTP_TIMEOUT = 10


class MailError(Exception):
    """The email could not be sent."""


def send_email(to: str, subject: str, body: str) -> None:
    message = EmailMessage()
    message["From"] = settings.smtp_from
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)

    try:
        # without local_hostname, smtplib looks up this computer's full name first,
        # which took 35 seconds on a Mac
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port,
                          local_hostname=socket.gethostname(), timeout=SMTP_TIMEOUT) as smtp:
            # a local test server has no login; real ones (like Gmail on 587) need TLS first
            if settings.smtp_user:
                smtp.starttls()
                smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(message)
    except smtplib.SMTPAuthenticationError:
        raise MailError("The mail server rejected the login. Check SMTP_USER and SMTP_PASSWORD.")
    except smtplib.SMTPRecipientsRefused:
        raise MailError(f"The mail server refused the address {to}.")
    except (OSError, smtplib.SMTPException) as e:
        raise MailError(f"Can't send through {settings.smtp_host}:{settings.smtp_port}: {e}")

    log.info("Email sent: subject=%r", subject)
