"""Email delivery for reports.

Sends the generated report file(s) as email attachments via ``smtplib``.

Credentials are read from environment variables only (never stored in
files, never logged): ``SMTP_HOST``, ``SMTP_PORT``, ``SMTP_USER``,
``SMTP_PASSWORD``. The sender default is ``SMTP_USER``.

A dry-run mode validates configuration and prints the would-be email
without ever connecting to the network, keeping offline verification
safe (OWASP A07 / A02 — no silent credential exposure, no surprise
network egress).
"""

from __future__ import annotations

import os
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formatdate
from pathlib import Path

DEFAULT_HOST = "localhost"
DEFAULT_PORT = 587


class MailerError(Exception):
    """Raised when email configuration is invalid or sending fails."""


@dataclass(frozen=True)
class MailConfig:
    """SMTP settings resolved from the environment.

    Args:
        host: SMTP server host.
        port: SMTP server port.
        user: Login username (also the default sender).
        password: Login password.
    """

    host: str
    port: int
    user: str
    password: str

    @classmethod
    def from_env(cls) -> "MailConfig":
        """Build a config from ``SMTP_HOST``/``SMTP_PORT``/``SMTP_USER``/``SMTP_PASSWORD``."""
        return cls(
            host=os.environ.get("SMTP_HOST", DEFAULT_HOST),
            port=int(os.environ.get("SMTP_PORT", DEFAULT_PORT)),
            user=os.environ.get("SMTP_USER", ""),
            password=os.environ.get("SMTP_PASSWORD", ""),
        )


def build_message(subject: str, body: str, to: list[str], attachments: list[Path]) -> EmailMessage:
    """Construct a multipart email with attachments (no network)."""
    if not to:
        raise MailerError("No recipients provided")
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = os.environ.get("SMTP_USER", "reports@localhost")
    msg["To"] = ", ".join(to)
    msg["Date"] = formatdate(localtime=True)
    msg.set_content(body or "Please see the attached report.")

    for path in attachments:
        path = Path(path)
        if not path.is_file():
            raise MailerError(f"Attachment not found: {path}")
        msg.add_attachment(
            path.read_bytes(),
            maintype="application",
            subtype="octet-stream",
            filename=path.name,
        )
    return msg


def send(config: MailConfig, message: EmailMessage, dry_run: bool = False) -> str | None:
    """Deliver ``message`` via SMTP.

    Args:
        config: SMTP configuration.
        message: The prepared email.
        dry_run: If True, validate and report without connecting.

    Returns:
        The SMTP ``sendmail`` result (usually ``{}``) on real send, or the
        recipients list on dry-run.

    Raises:
        MailerError: If credentials are incomplete or sending fails.
    """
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
            result = server.send_message(message)
        return result
    except (OSError, smtplib.SMTPException) as exc:
        raise MailerError(f"SMTP send failed: {exc}") from exc
