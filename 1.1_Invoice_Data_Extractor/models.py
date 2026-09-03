"""Domain models for extracted invoice data.

These are pure data containers with no I/O or parsing logic, keeping the
domain cleanly separated from the extraction and persistence layers
(Single Responsibility Principle).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date


@dataclass
class LineItem:
    """A single line on an invoice (a purchased good or service).

    Attributes:
        description: Human-readable name of the item.
        quantity: Number of units ordered.
        unit_price: Price per single unit.
        amount: Extended line total (quantity * unit_price).
    """

    description: str
    quantity: float | None = None
    unit_price: float | None = None
    amount: float | None = None


@dataclass
class Invoice:
    """One extracted invoice.

    Attributes:
        source_file: Path of the file this invoice was parsed from.
        vendor: Name of the selling party.
        amount: Invoice total.
        date: Invoice/billing date.
        invoice_number: Optional reference number assigned by the vendor.
        line_items: Itemized rows from the invoice body.
    """

    source_file: str
    vendor: str | None = None
    amount: float | None = None
    date: date | None = None
    invoice_number: str | None = None
    line_items: list[LineItem] = field(default_factory=list)
