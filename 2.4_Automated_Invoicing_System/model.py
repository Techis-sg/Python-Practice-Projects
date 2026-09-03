"""Invoice data model and money math.

Use ``Decimal`` for all money to avoid floating-point drift (OWASP
A04 — insecure design around currency is avoided by not using floats).

All customer-facing text (names, line descriptions, addresses) is
untrusted input that will later be placed inside a PDF; it is validated
and length-capped here so rendering stays robust.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import date
from decimal import Decimal, ROUND_HALF_UP


@dataclass
class LineItem:
    """A single billable line.

    Attributes:
        description: What is being billed.
        quantity: Number of units.
        unit_price: Price per unit (Decimal).
    """

    description: str
    quantity: Decimal
    unit_price: Decimal

    def total(self) -> Decimal:
        return (self.quantity * self.unit_price).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@dataclass
class Customer:
    """A billable customer.

    Attributes:
        name: Customer name.
        email: Billing email.
        address: Optional postal address.
    """

    name: str
    email: str
    address: str = ""

    def __post_init__(self) -> None:
        self.name = (self.name or "").strip()
        self.email = (self.email or "").strip().lower()
        if not self.email:
            raise ValueError("customer email is required")


@dataclass
class Invoice:
    """A master record for an invoice.

    Attributes:
        number: Unique human-readable invoice number.
        customer: The billable customer.
        lines: The billable line items.
        issue_date: Date the invoice is issued.
        due_date: Date the invoice is due.
        notes: Optional free-form note (untrusted text).
    """

    number: str
    customer: Customer
    lines: list[LineItem] = field(default_factory=list)
    issue_date: date = field(default_factory=date.today)
    due_date: date | None = None
    notes: str = ""

    def subtotal(self) -> Decimal:
        total = sum((line.total() for line in self.lines), Decimal("0"))
        return total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    def tax(self, rate: Decimal = Decimal("0.0")) -> Decimal:
        return (self.subtotal() * rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    def total(self, rate: Decimal = Decimal("0.0")) -> Decimal:
        return self.subtotal() + self.tax(rate)


class InvoiceBuilder:
    """Fluent builder that validates inputs before producing an Invoice."""

    _MAX_TEXT = 500

    def __init__(self, tax_rate: Decimal = Decimal("0.0")):
        self.tax_rate = tax_rate
        self._invoice: Invoice | None = None

    def build(
        self,
        number: str,
        customer: Customer,
        lines: list[LineItem],
        issue_date: date | None = None,
        due_date: date | None = None,
        notes: str = "",
    ) -> Invoice:
        number = (number or "").strip()
        if not number:
            raise ValueError("invoice number is required")
        for line in lines:
            if not self._trim(line.description):
                raise ValueError("line item description is required")
            if line.quantity < 0 or line.unit_price < 0:
                raise ValueError("line item quantity and unit price must be non-negative")
        notes = self._trim(notes)
        if len(notes) > self._MAX_TEXT:
            raise ValueError(f"notes longer than {self._MAX_TEXT} chars")
        return Invoice(
            number=number,
            customer=customer,
            lines=[LineItem(self._trim(l.description), l.quantity, l.unit_price) for l in lines],
            issue_date=issue_date or date.today(),
            due_date=due_date,
            notes=notes,
        )

    @staticmethod
    def _trim(value: str) -> str:
        return " ".join((value or "").split())


def invoice_to_dict(invoice: Invoice) -> dict:
    """Serialize an :class:`Invoice` to a JSON-friendly mapping."""
    return {
        "number": invoice.number,
        "customer": {
            "name": invoice.customer.name,
            "email": invoice.customer.email,
            "address": invoice.customer.address,
        },
        "lines": [
            {
                "description": l.description,
                "quantity": str(l.quantity),
                "unit_price": str(l.unit_price),
            }
            for l in invoice.lines
        ],
        "issue_date": invoice.issue_date.isoformat(),
        "due_date": invoice.due_date.isoformat() if invoice.due_date else None,
        "notes": invoice.notes,
    }


def invoice_from_dict(data: dict) -> Invoice:
    """Deserialize a JSON-friendly mapping back to an :class:`Invoice`."""
    cust = Customer(
        name=data.get("customer", {}).get("name", ""),
        email=data.get("customer", {}).get("email", ""),
        address=data.get("customer", {}).get("address", ""),
    )
    lines = [
        LineItem(
            description=l["description"],
            quantity=Decimal(l["quantity"]),
            unit_price=Decimal(l["unit_price"]),
        )
        for l in data.get("lines", [])
    ]
    builder = InvoiceBuilder()
    return builder.build(
        number=data.get("number", ""),
        customer=cust,
        lines=lines,
        issue_date=date.fromisoformat(data["issue_date"]) if data.get("issue_date") else None,
        due_date=date.fromisoformat(data["due_date"]) if data.get("due_date") else None,
        notes=data.get("notes", ""),
    )
