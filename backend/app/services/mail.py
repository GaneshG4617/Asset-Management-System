from email.message import EmailMessage
import smtplib

from app.core.config import get_settings


class MailError(Exception):
    """Raised when SMTP is missing or the message cannot be sent."""


def mail_configured() -> bool:
    settings = get_settings()
    return bool(settings.smtp_user and settings.smtp_password)


def send_email(to: str, subject: str, body: str) -> None:
    settings = get_settings()
    if not mail_configured():
        raise MailError("SMTP is not configured")

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings.smtp_from_address
    message["To"] = to
    message.set_content(body)

    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as smtp:
            smtp.starttls()
            smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(message)
    except OSError as exc:
        raise MailError("Failed to send email") from exc


def send_password_reset_otp(to: str, otp: str) -> None:
    minutes = get_settings().otp_expire_minutes
    send_email(
        to=to,
        subject="Your password reset code",
        body=(
            f"Your Asset Management System reset code is {otp}. "
            f"It expires in {minutes} minutes.\n\n"
            "If you did not request this, you can ignore this email."
        ),
    )
