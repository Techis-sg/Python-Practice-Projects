"""SMTP delivery for meeting invitations.

Sends the invitation email via smtplib over STARTTLS. Credentials are
read from the environment only and never logged or embedded. A dry-run
mode validates everything without opening a connection.
"""

from __future__ import annotations

import os
import smtplib
from email.message import EmailMessage


class Mailer:
    """Deliver email messages with smtplib (STARTTLS) or dry-run.

    Args:
        host: SMTP server hostname.
        port: SMTP server port (default 587).
        username: Login user (falls back to ``SMTP_USER`` env).
        password: Login password (falls back to ``SMTP_PASSWORD`` env).
        use_tls: Wrap the connection with STARTTLS (default True).
    """

    def __init__(
        self,
        host: str,
        port: int = 587,
        username: str | None = None,
        password: str | None = None,
        use_tls: bool = True,
    ) -> None:
        self.host = host
        self.port = port
        self.username = username or os.environ.get("SMTP_USER")
        self.password = password or os.environ.get("SMTP_PASSWORD")
        self.use_tls = use_tls

    def send(self, msg: EmailMessage, dry_run: bool) -> str:
        """Send ``msg``.

        Args:
            msg: The message to deliver.
            dry_run: If True, validate and report without connecting.

        Returns:
            A human-readable summary of what was (or would be) sent.
        """
        recipients = msg["To"]
        subject = msg["Subject"]
        if dry_run:
            summary = (
                f"[dry-run] would send '{subject}' to {recipients} "
                f"via {self.host}:{self.port}"
            )
            print(summary)
            return summary
        if not self.username or not self.password:
            raise ValueError(
                "SMTP credentials missing; set SMTP_USER/SMTP_PASSWORD or pass --dry-run"
            )
        with smtplib.SMTP(self.host, self.port, timeout=30) as server:
            if self.use_tls:
                server.starttls()
            server.login(self.username, self.password)
            server.send_message(msg)
        return f"Invitation sent to {recipients}"
