"""async SMTP via aiosmtplib. Compatible with any smtp relay

To made this extendible, i added templates, each template uses {{key}}
placeholders replaced by a simple str.replace loop.  To add a new email:
  1. Create app/templates/email/<name>.html
  2. Add a send_<name>(...) function here that calls _send()
  that's it.
"""

import logging
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

import aiosmtplib

from app.core.config import settings

logger = logging.getLogger(__name__)

_TEMPLATE_DIR = Path(__file__).parent.parent / "templates" / "email"


def _render(name: str, **ctx: str) -> str:
    # load template and replace placeholders
    html = (_TEMPLATE_DIR / f"{name}.html").read_text()
    for key, value in ctx.items():
        html = html.replace("{{" + key + "}}", value)
    return html


def _build_message(to: str, subject: str, html: str) -> MIMEMultipart:
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = f"{settings.APP_NAME} <{settings.EMAIL_FROM}>"
    msg["To"] = to
    msg.attach(MIMEText(html, "html"))
    return msg


async def _send(*, to: str, subject: str, html: str) -> None:
    """Dispatch one email via SMTP"""

    msg = _build_message(to, subject, html)
    try:
        await aiosmtplib.send(
            msg,
            hostname=settings.SMTP_HOST,
            port=settings.SMTP_PORT,
            username=settings.SMTP_USER or None,
            password=settings.SMTP_PASSWORD or None,
            use_tls=settings.SMTP_TLS,
            start_tls=settings.SMTP_STARTTLS,
        )
    except Exception:
        logger.warning("Failed to send email to %s (subject: %s)", to, subject)


async def send_welcome(to: str, name: str | None = None) -> None:
    """Send welcome email on register/onboard"""
    html = _render(
        "welcome",
        greeting=f"Hi {name}," if name else "Hi,",
        app_name=settings.APP_NAME,
    )
    await _send(to=to, subject=f"Welcome to {settings.APP_NAME}", html=html)


async def send_verification(to: str, token: str) -> None:
    """Send an email address verification link."""
    url = f"{settings.FRONTEND_URL}/verify-email?token={token}"
    html = _render(
        "verify_email",
        url=url,
        expire_hours=str(settings.EMAIL_VERIFY_EXPIRE_HOURS),
    )
    await _send(to=to, subject=f"Verify your email — {settings.APP_NAME}", html=html)


async def send_password_reset(to: str, token: str) -> None:
    """Send a password reset link."""
    url = f"{settings.FRONTEND_URL}/reset-password?token={token}"
    html = _render(
        "password_reset",
        url=url,
        expire_hours=str(settings.EMAIL_RESET_EXPIRE_HOURS),
    )
    await _send(to=to, subject=f"Reset your password — {settings.APP_NAME}", html=html)


async def send_invitation(to: str, as_role: str, org_name: str, inviter_name: str, token: str) -> None:
    """Send an org invitation link."""
    url = f"{settings.FRONTEND_URL}/accept-invitation?token={token}"
    html = _render(
        "invite",
        org_name=org_name,
        inviter_name=inviter_name,
        role=as_role,
        url=url,
        expire_hours=str(settings.INVITE_EXPIRE_HOURS),
    )
    await _send(to=to, subject=f"You've been invited to join {org_name} on {settings.APP_NAME}", html=html)
