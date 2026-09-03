"""Invoice store: persistence and payment/due tracking.

Invoices and payments are persisted to a single JSON document written
atomically (temp file + replace) so a crash mid-write cannot corrupt
billing history (OWASP A09). Payments are idempotent-keyed so the same
payment cannot be double-counted.
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation

from model import Invoice, invoice_from_dict, invoice_to_dict


@dataclass
class Payment:
    """A recorded payment against an invoice.

    Attributes:
        invoice_number: The invoice being paid.
        amount: Amount received (Decimal).
        date_received: When the payment arrived.
        reference: Optional idempotency key / external reference.
    """

    invoice_number: str
    amount: Decimal
    date_received: str | None = None
    reference: str = ""


class InvoiceStore:
    """JSON-backed collection of invoices and payments.

    Args:
        path: Path to the JSON store file.
    """

    def __init__(self, path: str) -> None:
        self.path = path
        self._invoices: dict[str, Invoice] = {}
        self._payments: list[Payment] = []
        self._load()

    def _load(self) -> None:
        if not os.path.exists(self.path):
            return
        with open(self.path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        for raw in data.get("invoices", []):
            invoice = invoice_from_dict(raw)
            self._invoices[invoice.number] = invoice
        for raw in data.get("payments", []):
            self._payments.append(
                Payment(
                    invoice_number=raw["invoice_number"],
                    amount=Decimal(raw["amount"]),
                    date_received=raw.get("date_received"),
                    reference=raw.get("reference", ""),
                )
            )

    def save(self) -> None:
        data = {
            "invoices": [invoice_to_dict(i) for i in self._invoices.values()],
            "payments": [
                {
                    "invoice_number": p.invoice_number,
                    "amount": str(p.amount),
                    "date_received": p.date_received,
                    "reference": p.reference,
                }
                for p in self._payments
            ],
        }
        _atomic_write(self.path, json.dumps(data, indent=2))

    def upsert(self, invoice: Invoice) -> None:
        """Add or replace ``invoice``, then persist."""
        self._invoices[invoice.number] = invoice
        self.save()

    def get(self, number: str) -> Invoice | None:
        return self._invoices.get(number)

    def all(self) -> list[Invoice]:
        return sorted(self._invoices.values(), key=lambda i: i.number)

    def record_payment(self, amount: str, invoice_number: str, reference: str = "") -> Payment:
        """Record a payment, guarding against double counting by reference."""
        invoice = self._invoices.get(invoice_number)
        if invoice is None:
            raise KeyError(f"invoice {invoice_number!r} not found")
        try:
            dec = Decimal(amount)
        except (InvalidOperation, ValueError) as exc:
            raise ValueError(f"invalid payment amount {amount!r}") from exc
        if dec < 0:
            raise ValueError("payment amount cannot be negative")
        if reference and any(p.reference == reference for p in self._payments):
            raise ValueError(f"payment {reference!r} already recorded (idempotency)")
        payment = Payment(
            invoice_number=invoice_number,
            amount=dec,
            date_received=date.today().isoformat(),
            reference=reference,
        )
        self._payments.append(payment)
        self.save()
        return payment

    def paid_total(self, invoice_number: str) -> Decimal:
        return sum(
            (p.amount for p in self._payments if p.invoice_number == invoice_number),
            Decimal("0"),
        )

    def amount_due(self, invoice_number: str, tax_rate: Decimal = Decimal("0.0")) -> Decimal:
        invoice = self._invoices.get(invoice_number)
        if invoice is None:
            raise KeyError(invoice_number)
        return invoice.total(tax_rate) - self.paid_total(invoice_number)


def _atomic_write(path: str, content: str) -> None:
    directory = os.path.dirname(os.path.abspath(path)) or "."
    fd, tmp = tempfile.mkstemp(dir=directory, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
