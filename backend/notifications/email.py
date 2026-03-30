"""
CampusPass — Email Module
SMTP email sending with graceful fallback when not configured.
"""

import os
import logging
from typing import Optional

logger = logging.getLogger("campuspass.email")

# Email configuration (from environment variables)
SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMTP_FROM = os.getenv("SMTP_FROM", "noreply@campuspass.rguktn.ac.in")

EMAIL_ENABLED = bool(SMTP_HOST and SMTP_USER and SMTP_PASSWORD)


async def send_email(
    to_email: str,
    subject: str,
    body: str,
) -> bool:
    """
    Send an email via SMTP. Returns True on success, False on failure.
    Gracefully falls back to logging when SMTP is not configured.
    """
    if not EMAIL_ENABLED:
        logger.info(f"[Email Skipped - SMTP not configured] To: {to_email}, Subject: {subject}")
        return False

    try:
        from fastapi_mail import FastMail, MessageSchema, ConnectionConfig

        conf = ConnectionConfig(
            MAIL_USERNAME=SMTP_USER,
            MAIL_PASSWORD=SMTP_PASSWORD,
            MAIL_FROM=SMTP_FROM,
            MAIL_PORT=SMTP_PORT,
            MAIL_SERVER=SMTP_HOST,
            MAIL_STARTTLS=True,
            MAIL_SSL_TLS=False,
            USE_CREDENTIALS=True,
            VALIDATE_CERTS=True,
        )

        message = MessageSchema(
            subject=subject,
            recipients=[to_email],
            body=body,
            subtype="html",
        )

        fm = FastMail(conf)
        await fm.send_message(message)
        logger.info(f"[Email Sent] To: {to_email}, Subject: {subject}")
        return True

    except Exception as e:
        logger.error(f"[Email Failed] To: {to_email}, Error: {str(e)}")
        return False
