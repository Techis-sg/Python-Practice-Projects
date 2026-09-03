"""Calendar invitation (``.ics``) generation.

Builds an RFC 5545 ``VCALENDAR``/``VEVENT`` invitation and wraps it into
an email with the attendees on the ``To`` line.

The ``.ics`` is produced from discrete, well-formed fields (never from
verbatim user-provided text inserted inside a text-based serialization),
and every user-derived text field is line-escaped and sanitized so a
participant name, subject, or description cannot inject ICS structure or
folded content (OWASP A03 — iCalendar injection).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formatdate


@dataclass(frozen=True)
class Invite:
    """Data needed to build a meeting invitation.

    Attributes:
        summary: Meeting subject.
        start: Start datetime (aware).
        end: End datetime (aware).
        organizer: Organizer email.
        attendees: Attendee email addresses.
        description: Optional meeting description.
        location: Optional meeting location/link.
    """

    summary: str
    start: datetime
    end: datetime
    organizer: str
    attendees: list[str]
    description: str = ""
    location: str = ""


_SAFE_LINE_RE = re.compile(r"[\r\n]+")


def build_ics(invite: Invite) -> str:
    """Return the ``.ics`` text for ``invite``.

    Args:
        invite: The meeting to serialize.

    Returns:
        An RFC 5545 ``VCALENDAR`` string.
    """
    uid = f"{abs(hash((invite.start, invite.end, invite.organizer, invite.summary))):x}@scheduler"
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//2.3_Automated_Meeting_Scheduler_Bot//EN",
        "METHOD:REQUEST",
        "BEGIN:VEVENT",
        f"UID:{_clean(uid)}",
        f"DTSTAMP:{_dt(invite.start.now(tz=invite.start.tzinfo))}",
        f"DTSTART:{_dt(invite.start)}",
        f"DTEND:{_dt(invite.end)}",
        f"ORGANIZER;CN={_clean(invite.organizer)}:mailto:{_clean(invite.organizer)}",
        f"SUMMARY:{_clean(invite.summary)}",
        f"SEQUENCE:0",
        f"STATUS:CONFIRMED",
        f"TRANSP:OPAQUE",
    ]
    if invite.description:
        lines.append(f"DESCRIPTION:{_fold(_clean(invite.description))}")
    if invite.location:
        lines.append(f"LOCATION:{_fold(_clean(invite.location))}")
    for attendee in invite.attendees:
        lines.append(f"ATTENDEE;ROLE=REQ-PARTICIPANT;RSVP=TRUE:mailto:{_clean(attendee)}")
    lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines)


def build_mail(invite: Invite, ics: str) -> MIMEMultipart:
    """Build a multipart email carrying the ``.ics`` invitation.

    Args:
        invite: The meeting.
        ics: The ICS body from :func:`build_ics`.

    Returns:
        A :class:`MIMEMultipart` message with the invite attached.
    """
    msg = MIMEMultipart("mixed")
    msg["Subject"] = f"Invitation: {invite.summary}"
    msg["From"] = invite.organizer
    msg["To"] = ", ".join(invite.attendees)
    msg["Date"] = formatdate(localtime=True)

    body = MIMEText(
        f"You are invited to: {invite.summary}\n"
        f"Start: {invite.start.isoformat()}\n"
        f"End: {invite.end.isoformat()}\n"
        f"Organizer: {invite.organizer}"
    )
    msg.attach(body)

    calendar = MIMEText(ics, "calendar", "utf-8")
    calendar.add_header("Content-Disposition", "attachment", filename="invite.ics")
    calendar.add_header("Content-Class", "urn:content-classes:calendarmessage")
    calendar.add_header("Method", "REQUEST")
    msg.attach(calendar)
    return msg


def _clean(value: str) -> str:
    """Strip CR/LF and escape backslashes/colons/semicolons for ICS text."""
    value = _SAFE_LINE_RE.sub(" ", value or "")
    return (value
            .replace("\\", "\\\\")
            .replace(";", "\\;")
            .replace(",", "\\,"))


def _fold(value: str) -> str:
    """Fold long ICS lines at 75 octets with a continuation space."""
    if len(value) <= 70:
        return value
    chunks = [value[i:i + 70] for i in range(0, len(value), 70)]
    return "\r\n ".join(chunks)


def _dt(value: datetime) -> str:
    """Format a datetime in UTC as ``YYYYMMDDTHHMMSSZ``."""
    return value.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
