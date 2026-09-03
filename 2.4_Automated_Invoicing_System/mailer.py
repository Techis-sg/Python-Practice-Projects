"""SMTP delivery of invoice PDFs.

Sends the rendered PDF as an attachment via smtplib over STARTTLS.
Credentials come from the environment only and are never logged.
``dry_run`` validates everything without opening a connection.
"""

from __future__ import annotations

import os
import smtplib
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr


class Mailer:
    """Deliver a PDF invoice email.

    Args:
        host: SMTP host.
        port: SMTP port.
        username: Login user (falls back to ``SMTP_USER``).
        password: Login password (falls back to ``SMTP_PASSWORD``).
        use_tls: Enable STARTTLS (default True).
    """

    def __init__(self, host: str, port: int = 587, username: str | None = None,
                 password: str | None = None, use_tls: bool = True) -> None:
        self.host = host
        self.port = port
        self.username = username or os.environ.get("SMTP_USER")
        self.password = password or os.environ.get("SMTP_PASSWORD")
        self.use_tls = use_tls

    def send(self, to_email: str, customer_name: str, subject: str, pdf_bytes: bytes,
             pdf_name: str, dry_run: bool) -> str:
        """Send ``pdf_bytes`` to ``to_email``.

        Args:
            to_email: Recipient address.
            customer_name: Recipient display name (untrusted; header-safe).
            subject: Email subject.
            pdf_bytes: The invoice PDF content.
            pdf_name: The attachment file name.
            dry_run: If True, validate and report without connecting.

        Returns:
            A summary of what was (or would be) sent.
        """
        body = MIMEText("Please find your invoice attached.", "plain", "utf-8")
        msg = MIMEMultipart("mixed")
        msg["From"] = self.username or "invoicing@example.com"
        msg["To"] = formataddr((_safe_header(customer_name), to_email))
        msg["Subject"] = _safe_header(subject)
        pdf = MIMEApplication(pdf_bytes, "pdf")
        pdf.add_header("Content-Disposition", "attachment",
                       filename=_safe_header(pdf_name))
        msg.attach(body)
        msg.attach(pdf)

        if dry_run:
            summary = f"[dry-run] would send '{subject}' to {to_email} via {self.host}:{self.port}"
            print(summary)
            return summary
        if not self.username or not self.password:
            raise ValueError("SMTP credentials missing; set SMTP_USER/SMTP_PASSWORD or --dry-run")
        with smtplib.SMTP(self.host, self.port, timeout=30) as server:
            if self.use_tls:
                server.starttls()
            server.login(self.username, self.password)
            server.send_message(msg)
        return f"Invoice sent to {to_email}"


def _safe_header(value: str) -> str:
    """Remove CR/LF so untrusted values cannot inject email headers."""
    return "".join(c for c in (value or "") if c not in "\r\n")
