from email.message import EmailMessage
import smtplib
import ssl
from app.core.config import settings


def send_auth_email(recipient: str, subject: str, action_url: str, action_label: str) -> None:
    if not settings.smtp_host or not settings.smtp_from_email:
        if settings.app_env.lower() == "production":
            raise RuntimeError("Email delivery is not configured")
        return
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings.smtp_from_email
    message["To"] = recipient
    message.set_content(
        f"Use the link below to {action_label}. The link expires automatically and can only be used once.\n\n"
        f"{action_url}\n\nIf you did not request this, you can ignore this email."
    )
    context = ssl.create_default_context()
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as server:
        if settings.smtp_use_tls:
            server.starttls(context=context)
        if settings.smtp_username:
            server.login(settings.smtp_username, settings.smtp_password)
        server.send_message(message)
