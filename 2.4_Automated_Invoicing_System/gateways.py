"""Payment gateway integration seam (online payments).

Provides a small :class:`PaymentGateway` abstraction. The Stripe-backed
implementation is lazily imported (the SDK is an optional dependency),
and it requires a ``STRIPE_API_KEY`` environment variable. Without a key
or SDK it fails fast with a clear message rather than silently degrading
(OWASP A02 — secrets come from the environment only).
"""

from __future__ import annotations

import os
import uuid
from abc import ABC, abstractmethod
from decimal import Decimal


class PaymentGateway(ABC):
    """Create external payment intents for an invoice."""

    @abstractmethod
    def create_payment_link(self, invoice_number: str, amount: Decimal, currency: str = "usd") -> str:
        """Return an external payment link/checkout URL for ``amount``."""
        raise NotImplementedError


class StripeGateway(PaymentGateway):
    """Stripe checkout integration.

    Args:
        api_key: Stripe secret key (defaults to ``STRIPE_API_KEY`` env).
    """

    def __init__(self, api_key: str | None = None) -> None:
        self.api_key = api_key or os.environ.get("STRIPE_API_KEY")
        if not self.api_key:
            raise ValueError("STRIPE_API_KEY must be set to use the Stripe gateway")

    def create_payment_link(self, invoice_number: str, amount: Decimal, currency: str = "usd") -> str:
        try:
            import stripe  # optional dependency
        except ImportError as exc:  # pragma: no cover - depends on env
            raise ValueError("pip install stripe to use the Stripe gateway") from exc
        stripe.api_key = self.api_key
        session = stripe.checkout.Session.create(
            mode="payment",
            payment_method_types=["card"],
            line_items=[{
                "price_data": {
                    "currency": currency,
                    "product_data": {"name": f"Invoice {invoice_number}"},
                    "unit_amount_decimal": str(amount.quantize(Decimal("0.01")) * 100),
                },
                "quantity": 1,
            }],
            metadata={"invoice_number": invoice_number},
        )
        return session.url


class NullGateway(PaymentGateway):
    """A no-op gateway used when no online payment is configured."""

    def __init__(self):
        self._fake = f"{uuid.uuid4()}"

    def create_payment_link(self, invoice_number: str, amount: Decimal, currency: str = "usd") -> str:
        return f"mock://payment/{self._fake}/{invoice_number}"


def build_gateway(name: str) -> PaymentGateway:
    """Return the named gateway.

    Args:
        name: ``"stripe"`` or ``"null"``.

    Returns:
        A :class:`PaymentGateway`.
    """
    if name == "stripe":
        return StripeGateway()
    if name == "null":
        return NullGateway()
    raise ValueError(f"unknown gateway: {name!r}")
