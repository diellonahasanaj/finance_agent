"""SMTP email delivery for account verification and password reset."""
import asyncio
from html import escape
import logging
import smtplib
import ssl
from email.message import EmailMessage
from urllib.parse import quote, urlsplit

from app.core.config import settings

logger = logging.getLogger(__name__)


def is_configured() -> bool:
    """Return whether the minimum SMTP settings are usable without exposing them."""
    credentials_match = bool(settings.SMTP_USERNAME) == bool(settings.SMTP_PASSWORD)
    return bool(
        settings.SMTP_HOST.strip()
        and settings.SMTP_SENDER.strip()
        and credentials_match
        and 1 <= settings.SMTP_PORT <= 65535
        and _valid_frontend_url(settings.FRONTEND_URL)
    )


def _valid_frontend_url(value: str) -> bool:
    try:
        parsed = urlsplit(value)
        return parsed.scheme in {"http", "https"} and bool(parsed.netloc)
    except (TypeError, ValueError):
        return False


def _link(path: str, token: str) -> str:
    return f"{settings.FRONTEND_URL.rstrip('/')}{path}?token={quote(token, safe='')}"


def build_verification_link(token: str) -> str:
    """Build the existing frontend verification URL for an already-issued token."""
    return _link("/verify-email", token)


def _build_message(recipient: str, subject: str, title: str, instruction: str, link: str) -> EmailMessage:
    safe_title = escape(title)
    safe_instruction = escape(instruction)
    safe_link = escape(link, quote=True)
    message = EmailMessage()
    message["From"] = settings.SMTP_SENDER
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(f"{title}\n\n{instruction}\n\n{link}\n\nIf you did not request this, you can ignore this message.")
    message.add_alternative(
        f"<html><body><h2>{safe_title}</h2><p>{safe_instruction}</p>"
        f'<p><a href="{safe_link}">Continue</a></p>'
        "<p>If you did not request this, you can ignore this message.</p></body></html>",
        subtype="html",
    )
    return message


def _deliver(message: EmailMessage) -> bool:
    if not is_configured():
        return False
    try:
        context = ssl.create_default_context()
        if settings.SMTP_PORT == 465:
            with smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, context=context, timeout=15) as smtp:
                if settings.SMTP_USERNAME:
                    smtp.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
                smtp.send_message(message)
        else:
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as smtp:
                smtp.ehlo()
                smtp.starttls(context=context)
                smtp.ehlo()
                if settings.SMTP_USERNAME:
                    smtp.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
                smtp.send_message(message)
        return True
    except Exception:
        # SMTP exceptions can contain server details. Never log them or message data.
        logger.warning("SMTP email delivery failed.")
        return False


async def _send(recipient: str, subject: str, title: str, instruction: str, path: str, token: str) -> bool:
    if not is_configured():
        return False
    message = _build_message(recipient, subject, title, instruction, _link(path, token))
    return await asyncio.to_thread(_deliver, message)


async def send_verification_email(email: str, token: str) -> bool:
    return await _send(
        email,
        "Verify your Personal Finance Advisor account",
        "Verify your email address",
        "Use this link to verify your account. The link expires after 24 hours.",
        "/verify-email",
        token,
    )


async def send_password_reset_email(email: str, token: str) -> bool:
    return await _send(
        email,
        "Reset your Personal Finance Advisor password",
        "Reset your password",
        "Use this link to choose a new password. The link expires after one hour.",
        "/reset-password",
        token,
    )


def get_email_template(template_type: str, data: dict) -> str:
    """Retained for compatibility with existing callers; templates contain no secrets."""
    templates = {
        "verification": '<h2>Verify your email address</h2><p><a href="{verification_link}">Verify account</a></p>',
        "password_reset": '<h2>Reset your password</h2><p><a href="{reset_link}">Reset password</a></p>',
        "welcome": (
            "<h2>Welcome to Personal Finance Advisor!</h2>"
            "<p>Your account has been verified. You can now sign in and use your account.</p>"
            f'<p><a href="{settings.FRONTEND_URL.rstrip("/")}/dashboard">Open your dashboard</a></p>'
        ),
    }
    template = templates.get(template_type)
    return template.format(**data) if template else ""
