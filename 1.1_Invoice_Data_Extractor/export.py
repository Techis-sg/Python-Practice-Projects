"""Persistence layer: writes extracted invoices to CSV.

A separate module so the CSV format is the responsibility of a single,
swappable component (interface segregation). The export shape is:

    one invoice header row, then one row per line item, ending with a
    blank-separated invoice record.

This keeps the accountant-facing flat file readable while preserving
the one-to-many invoice -> line items relation.
"""

from __future__ import annotations

import csv
from pathlib import Path

from models import Invoice

_HEADER = [
    "source_file",
    "vendor",
    "date",
    "invoice_number",
    "item_description",
    "quantity",
    "unit_price",
    "amount",
]


def export_invoices(invoices: list[Invoice], path: Path) -> None:
    """Write ``invoices`` to a UTF-8 CSV file at ``path``.

    Creates parent directories as needed. Raises ``OSError`` on write
    failure so callers can surface the problem.

    Args:
        invoices: Invoices to persist, in order.
        path: Destination CSV file path.
    """
    if not invoices:
        _write_empty(path)
        return

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(_HEADER)
        for invoice in invoices:
            _write_invoice(writer, invoice)


def _write_invoice(writer: csv.writer, invoice: Invoice) -> None:
    """Emit one CSV row per line item for a single invoice."""
    if not invoice.line_items:
        writer.writerow(_row(invoice, None))
        return

    for item in invoice.line_items:
        writer.writerow(_row(invoice, item))


def _row(invoice: Invoice, item) -> list[object]:
    """Flatten an invoice (and optional line item) into one CSV row."""
    return [
        invoice.source_file,
        invoice.vendor,
        invoice.date.isoformat() if invoice.date else "",
        invoice.invoice_number,
        item.description if item else "",
        item.quantity if item else "",
        item.unit_price if item else "",
        item.amount if item else "",
    ]


def _write_empty(path: Path) -> None:
    """Create a CSV with only the header row for an empty result set."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        csv.writer(handle).writerow(_HEADER)
