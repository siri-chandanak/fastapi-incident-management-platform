import logging
import smtplib
from email.message import EmailMessage

from incident_platform.config import EmailSettings
from incident_platform.services.notifications import (
    IncidentNotification,
)

logger = logging.getLogger(__name__)


class EmailService:
    def __init__(self, settings: EmailSettings) -> None:
        self._settings = settings

    def _send(
        self,
        recipient: str,
        subject: str,
        body: str,
    ) -> None:
        message = EmailMessage()
        message["From"] = self._settings.smtp_from
        message["To"] = recipient
        message["Subject"] = subject
        message.set_content(body)

        try:
            with smtplib.SMTP(
                host=self._settings.smtp_host,
                port=self._settings.smtp_port,
                timeout=self._settings.smtp_timeout_seconds,
            ) as smtp:
                smtp.send_message(message)

        except (smtplib.SMTPException, OSError):
            logger.warning("SMTP email delivery failed")

    def send_password_reset(
        self,
        recipient: str,
        token: str,
    ) -> None:
        minutes = self._settings.password_reset_token_minutes

        body = (
            "A password reset was requested for your "
            "Incident Management Platform account.\n\n"
            f"Your password reset token:\n{token}\n\n"
            f"This token expires in {minutes} minutes.\n\n"
            "Use this token in the password reset "
            "confirmation form or API.\n\n"
            "If you did not request a password reset, "
            "you can ignore this email."
        )

        self._send(
            recipient=recipient,
            subject="Incident Platform - Password Reset",
            body=body,
        )

    def send_password_changed(
        self,
        recipient: str,
    ) -> None:
        body = (
            "Your Incident Management Platform password "
            "has been changed successfully.\n\n"
            "Previous login sessions have been invalidated.\n\n"
            "If you did not perform this action, contact "
            "your system administrator immediately."
        )

        self._send(
            recipient=recipient,
            subject="Incident Platform - Password Changed",
            body=body,
        )

    def send_incident_notification(
        self,
        notification: IncidentNotification,
    ) -> None:

        body = (
            f"{notification.message}\n\n"
            f"Incident ID: {notification.incident_id}\n\n"
            "Log in to the Incident Management Platform "
            "to review the incident."
        )

        self._send(
            recipient=notification.recipient,
            subject=notification.subject,
            body=body,
        )
