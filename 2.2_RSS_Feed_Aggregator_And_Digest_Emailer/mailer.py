"""Email delivery for the digest (smtplib).

Sends a multipart/alternative email containing plain-text and HTML digest
parts via ``smtplib`` with STARTTLS.

SMTP credentials are read from environment variables only
(``SMTP_HOST``/``SMTP_PORT``/``SMTP_USER``/``SMTP_PASSWORD``) and are
never written to files, printed, or logged. A ``--dry-run`` mode validates
and prints the would-be email without any network connection.
"""

from __future__ import annotations

import os
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formatdate


class MailerError(Exception):
    """Raised when email configuration is invalid or sending fails."""


@dataclass(frozen=True)
class MailConfig:
    """SMTP settings resolved from the environment."""

    host: str
    port: int
    user: str
    password: str

    @classmethod
    def from_env(cls) -> "MailConfig":
        return cls(
            host=os.environ.get("SMTP_HOST", "localhost"),
            port=int(os.environ.get("SMTP_PORT", "587")),
            user=os.environ.get("SMTP_USER", ""),
            password=os.environ.get("SMTP_PASSWORD", ""),
        )


def build_digest_message(subject: str, to: list[str], plain: str, html: str) -> EmailMessage:
    """Construct a multipart/alternative digest email (no network)."""
    if not to:
        raise MailerError("No recipients provided")
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = os.environ.get("SMTP_USER", "digest@localhost")
    msg["To"] = ", ".join(to)
    msg["Date"] = formatdate(localtime=True)
    msg.set_content(plain)
    msg.add_alternative(html, subtype="html")
    return msg


def send(config: MailConfig, message: EmailMessage, dry_run: bool = False) -> str | None:
    """Deliver ``message`` via SMTP (or validate only in dry-run)."""
    if not config.user or not config.password:
        raise MailerError("SMTP_USER/SMTP_PASSWORD required to send (set env vars)")

    if dry_run:
        print(f"[dry-run] would send '{message['Subject']}' to {message['To']} "
              f"via {config.host}:{config.port}")
        return message["To"]

    try:
        with smtplib.SMTP(config.host, config.port, timeout=20) as server:
            server.ehlo()
            if server.has_extn("starttls"):
                server.starttls()
                server.ehlo()
            server.login(config.user, config.password)
            return server.send_message(message)
    except (OSError, smtplib.SMTPException) as exc:
        raise MailerError(f"SMTP send failed: {exc}") from exc
