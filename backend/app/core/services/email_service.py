import logging
from email.mime.text import MIMEText

import aiosmtplib

from app.core.config import settings

logger = logging.getLogger(__name__)


async def send_email(to: list[str], subject: str, body: str) -> bool:
    """Send an email via SMTP. Returns True on success, False on failure."""
    if not settings.SMTP_HOST:
        logger.warning("SMTP_HOST not configured, skipping email send")
        return False

    message = MIMEText(body, "html")
    message["From"] = settings.SMTP_FROM
    message["To"] = ", ".join(to)
    message["Subject"] = subject

    try:
        kwargs = {
            "hostname": settings.SMTP_HOST,
            "port": settings.SMTP_PORT,
            "timeout": 10,
        }
        if settings.SMTP_USER and settings.SMTP_PASSWORD:
            kwargs["username"] = settings.SMTP_USER
            kwargs["password"] = settings.SMTP_PASSWORD
            kwargs["use_tls"] = True

        await aiosmtplib.send(message, **kwargs)
        return True
    except Exception:
        logger.exception("Failed to send email to %s", to)
        return False


async def send_error_alert(error_id: str, module: str, endpoint: str, error_type: str, error_message: str) -> bool:
    """Send an error alert email to the configured recipients."""
    recipients = [
        addr.strip()
        for addr in settings.ERROR_ALERT_RECIPIENTS.split(",")
        if addr.strip()
    ]
    if not recipients:
        return False

    subject = f"[ARECHS ERROR] {module}: {error_type}"
    body = f"""
    <h2>ARECHS Error Alert</h2>
    <table border="1" cellpadding="8" cellspacing="0" style="border-collapse: collapse;">
        <tr><td><strong>Error ID</strong></td><td>{error_id}</td></tr>
        <tr><td><strong>Module</strong></td><td>{module}</td></tr>
        <tr><td><strong>Endpoint</strong></td><td>{endpoint}</td></tr>
        <tr><td><strong>Error Type</strong></td><td>{error_type}</td></tr>
        <tr><td><strong>Message</strong></td><td><pre>{error_message}</pre></td></tr>
    </table>
    <p>Check the error_log table for full traceback. Reference ID: <code>{error_id}</code></p>
    """
    return await send_email(recipients, subject, body)
