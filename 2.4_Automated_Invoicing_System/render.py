"""PDF invoice rendering.

Uses reportlab's low-level ``canvas`` text API rather than
``Paragraph``/``Table`` markup so that untrusted customer/line-item text
is drawn literally and cannot inject rich-text or graphic elements into
the PDF (OWASP A03 — the PDF is a rendering surface for untrusted text).
"""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas

from model import Invoice

_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def render_pdf(invoice: Invoice, out_path: str, tax_rate: Decimal = Decimal("0.0")) -> None:
    """Render ``invoice`` to a PDF at ``out_path``.

    Args:
        invoice: The invoice to render.
        out_path: Destination file path.
        tax_rate: Tax rate applied to the subtotal for display.
    """
    c = canvas.Canvas(out_path, pagesize=letter)
    width, height = letter

    c.setFillColor(colors.HexColor("#1f2937"))
    c.setFont("Helvetica-Bold", 18)
    c.drawString(0.9 * inch, height - 0.9 * inch, "INVOICE")

    c.setFont("Helvetica", 10)
    c.setFillColor(colors.HexColor("#6b7280"))
    c.drawString(0.9 * inch, height - 1.25 * inch, f"Number: {_t(invoice.number)}")
    c.drawString(0.9 * inch, height - 1.45 * inch, f"Issued: {invoice.issue_date.isoformat()}")
    if invoice.due_date:
        c.drawString(0.9 * inch, height - 1.65 * inch, f"Due: {_due(invoice.due_date)}")

    c.setFillColor(colors.HexColor("#111827"))
    c.setFont("Helvetica-Bold", 12)
    c.drawRightString(width - 0.9 * inch, height - 0.9 * inch, "BILL TO")
    c.setFont("Helvetica", 10)
    c.setFillColor(colors.HexColor("#374151"))
    name_lines = _wrap(_t(invoice.customer.name), 40)
    addr_lines = _wrap(_t(invoice.customer.address), 40)
    y = height - 1.1 * inch
    for ln in (name_lines + addr_lines):
        c.drawRightString(width - 0.9 * inch, y, ln)
        y -= 14

    # Line items
    start_y = height - 2.4 * inch
    c.setFont("Helvetica-Bold", 10)
    c.setFillColor(colors.HexColor("#111827"))
    c.drawString(0.9 * inch, start_y, "Description")
    c.drawRightString(width - 3.4 * inch, start_y, "Qty")
    c.drawRightString(width - 1.9 * inch, start_y, "Unit Price")
    c.drawRightString(width - 0.9 * inch, start_y, "Amount")
    c.setStrokeColor(colors.HexColor("#e5e7eb"))
    c.line(0.9 * inch, start_y - 6, width - 0.9 * inch, start_y - 6)

    y = start_y - 22
    c.setFont("Helvetica", 10)
    c.setFillColor(colors.HexColor("#374151"))
    for line in invoice.lines:
        desc_lines = _wrap(_t(line.description), 56)
        first = desc_lines[0] if desc_lines else ""
        c.drawString(0.9 * inch, y, first)
        c.drawRightString(width - 3.4 * inch, y, _num(line.quantity))
        c.drawRightString(width - 1.9 * inch, y, _money(line.unit_price))
        c.drawRightString(width - 0.9 * inch, y, _money(line.total()))
        for extra in desc_lines[1:]:
            y -= 14
            c.drawString(0.9 * inch, y, extra)
        y -= 22

    subtotal = invoice.subtotal()
    total = invoice.total(tax_rate)
    c.setFont("Helvetica", 10)
    block_y = y
    c.drawRightString(width - 3.4 * inch, block_y, "Subtotal")
    c.drawRightString(width - 0.9 * inch, block_y, _money(subtotal))
    if tax_rate:
        block_y -= 18
        c.drawRightString(width - 3.4 * inch, block_y, f"Tax ({_pct(tax_rate)})")
        c.drawRightString(width - 0.9 * inch, block_y, _money(total - subtotal))
    block_y -= 18
    c.setFont("Helvetica-Bold", 11)
    c.setFillColor(colors.HexColor("#111827"))
    c.drawRightString(width - 3.4 * inch, block_y, "Total")
    c.drawRightString(width - 0.9 * inch, block_y, _money(total))

    if invoice.notes:
        c.setFont("Helvetica-Oblique", 9)
        c.setFillColor(colors.HexColor("#6b7280"))
        c.setStringOrigin()
        note_y = 0.9 * inch
        for ln in _wrap(_t(invoice.notes), 90):
            c.drawString(0.9 * inch, note_y, ln)
            note_y -= 12

    c.showPage()
    c.save()


def _t(value: str) -> str:
    """Neutralize control characters in text destined for the PDF."""
    return _CONTROL_RE.sub("", value or "")


def _due(d: date) -> str:
    return d.isoformat()


def _wrap(text: str, width: int) -> list[str]:
    if not text:
        return []
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if len(trial) <= width:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _money(value: Decimal) -> str:
    return f"{value:,.2f}"


def _num(value: Decimal) -> str:
    # Strip trailing zeros for whole numbers.
    text = format(value.normalize(), "f")
    return text


def _pct(rate: Decimal) -> str:
    return f"{rate * 100:.2f}%"
