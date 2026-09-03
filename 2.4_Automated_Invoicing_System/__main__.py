"""Command-line interface for the automated invoicing system.

Commands:

* ``create`` — create an invoice (from CLI args) and persist it.
* ``list``   — list invoices and their paid/due balances.
* ``render`` — render an invoice to a PDF.
* ``pay``    — record a payment (idempotency-aware).
* ``due``    — report invoices with an outstanding balance.
* ``send``   — email the PDF invoice to the customer (dry-runnable).
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from decimal import Decimal, InvalidOperation

__version__ = "0.1.0"
from gateways import build_gateway
from mailer import Mailer
from model import Customer, InvoiceBuilder, LineItem
from render import render_pdf
from store import InvoiceStore

TAX_DEFAULT = Decimal("0.0")


def _store(args) -> InvoiceStore:
    return InvoiceStore(args.store)


def _tax(args) -> Decimal:
    try:
        return Decimal(args.tax if getattr(args, "tax", None) else "0")
    except InvalidOperation:
        raise ValueError("invalid tax rate")


def _lines(args) -> list[LineItem]:
    if getattr(args, "line", None):
        return [LineItem(args.line, Decimal(args.qty), Decimal(args.price))]
    raise ValueError("at least one --line/--qty/--price group is required")


def cmd_create(args) -> int:
    customer = Customer(name=args.customer, email=args.email, address=args.address or "")
    builder = InvoiceBuilder()
    lines = _lines(args)
    due = date.fromisoformat(args.due) if args.due else None
    invoice = builder.build(
        number=args.number,
        customer=customer,
        lines=lines,
        due_date=due,
        notes=args.notes or "",
    )
    store = _store(args)
    store.upsert(invoice)
    if args.render:
        out = args.render if args.render != "auto" else f"{invoice.number}.pdf"
        render_pdf(invoice, out, _tax(args))
    print(f"Created invoice {invoice.number} for {customer.name} "
          f"(total {invoice.total(_tax(args)):,.2f})")
    if args.json:
        print(json.dumps({"number": invoice.number, "total": str(invoice.total(_tax(args)))}))
    return 0


def cmd_list(args) -> int:
    store = _store(args)
    tax = _tax(args)
    rows = []
    for invoice in store.all():
        due = store.amount_due(invoice.number, tax)
        rows.append({
            "number": invoice.number,
            "customer": invoice.customer.name,
            "total": str(invoice.total(tax)),
            "paid": str(store.paid_total(invoice.number)),
            "due": str(due),
        })
    if args.json:
        print(json.dumps(rows, indent=2))
        return 0
    for r in rows:
        print(f"{r['number']:<12} {r['customer']:<24} total={r['total']:>9} "
              f"paid={r['paid']:>9} due={r['due']:>9}")
    return 0


def cmd_render(args) -> int:
    store = _store(args)
    invoice = store.get(args.number)
    if invoice is None:
        print(f"invoice {args.number!r} not found", file=sys.stderr)
        return 2
    out = args.out or f"{invoice.number}.pdf"
    render_pdf(invoice, out, _tax(args))
    print(f"Rendered {invoice.number} -> {out}")
    return 0


def cmd_pay(args) -> int:
    store = _store(args)
    payment = store.record_payment(
        amount=args.amount,
        invoice_number=args.number,
        reference=args.ref or "",
    )
    print(f"Recorded payment {payment.amount} against {args.number}"
          f" (reference={args.ref or '-'})")
    if args.json:
        print(json.dumps({"paid": str(store.paid_total(args.number)),
                          "due": str(store.amount_due(args.number, _tax(args)))}))
    return 0


def cmd_due(args) -> int:
    store = _store(args)
    tax = _tax(args)
    open_invoices = [
        inv for inv in store.all()
        if (store.amount_due(inv.number, tax) > 0)
    ]
    if args.json:
        print(json.dumps([
            {"number": inv.number, "customer": inv.customer.name,
             "due": str(store.amount_due(inv.number, tax))}
            for inv in open_invoices
        ], indent=2))
        return 0
    if not open_invoices:
        print("No outstanding invoices.")
        return 0
    total_due = sum(store.amount_due(i.number, tax) for i in open_invoices)
    for inv in open_invoices:
        print(f"{inv.number:<12} {inv.customer.name:<24} due="
              f"{store.amount_due(inv.number, tax):,.2f} (due {inv.due_date})")
    print(f"\nTotal outstanding: {total_due:,.2f}")
    return 0


def cmd_send(args) -> int:
    store = _store(args)
    invoice = store.get(args.number)
    if invoice is None:
        print(f"invoice {args.number!r} not found", file=sys.stderr)
        return 2
    render_pdf(invoice, args.tmp_pdf, _tax(args))
    with open(args.tmp_pdf, "rb") as fh:
        pdf_bytes = fh.read()
    to_email = args.email or invoice.customer.email
    subject = f"Invoice {invoice.number}"
    mailer = Mailer(args.smtp_host or "localhost", args.smtp_port, use_tls=not args.no_tls)
    mailer.send(
        to_email=to_email,
        customer_name=invoice.customer.name,
        subject=subject,
        pdf_bytes=pdf_bytes,
        pdf_name=f"{invoice.number}.pdf",
        dry_run=args.dry_run,
    )
    if args.json:
        print(json.dumps({"number": invoice.number, "to": to_email}))
    return 0


def cmd_paylink(args) -> int:
    store = _store(args)
    invoice = store.get(args.number)
    if invoice is None:
        print(f"invoice {args.number!r} not found", file=sys.stderr)
        return 2
    gateway = build_gateway(args.gateway)
    url = gateway.create_payment_link(args.number, invoice.total(_tax(args)), args.currency)
    print(f"Payment link for {args.number}: {url}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="2.4_Automated_Invoicing_System", description=__doc__)
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    def with_store(p):
        p.add_argument("--store", required=True, help="JSON store file")
        p.add_argument("--tax", default="0")
        p.add_argument("--json", action="store_true")

    p = sub.add_parser("create", help="create an invoice")
    with_store(p)
    p.add_argument("--number", required=True)
    p.add_argument("--customer", required=True)
    p.add_argument("--email", required=True)
    p.add_argument("--address", default="")
    p.add_argument("--line", help="first line description")
    p.add_argument("--qty", default="1")
    p.add_argument("--price", default="0")
    p.add_argument("--due", help="YYYY-MM-DD")
    p.add_argument("--notes", default="")
    p.add_argument("--render", nargs="?", const="auto", help="render PDF (path or 'auto')")
    p.set_defaults(func=cmd_create)

    p = sub.add_parser("list", help="list invoices with balances")
    with_store(p)
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("render", help="render invoice to PDF")
    with_store(p)
    p.add_argument("--number", required=True)
    p.add_argument("--out", help="output path")
    p.set_defaults(func=cmd_render)

    p = sub.add_parser("pay", help="record a payment")
    with_store(p)
    p.add_argument("--number", required=True)
    p.add_argument("--amount", required=True)
    p.add_argument("--ref", default="", help="idempotency key")
    p.set_defaults(func=cmd_pay)

    p = sub.add_parser("due", help="report outstanding balances")
    with_store(p)
    p.set_defaults(func=cmd_due)

    p = sub.add_parser("send", help="email the PDF invoice")
    p.add_argument("--store", required=True)
    p.add_argument("--number", required=True)
    p.add_argument("--email", help="override recipient")
    p.add_argument("--tmp-pdf", default="__invoice_tmp__.pdf")
    p.add_argument("--tax", default="0")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--smtp-host", default=None)
    p.add_argument("--smtp-port", type=int, default=587)
    p.add_argument("--no-tls", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_send)

    p = sub.add_parser("paylink", help="create an online payment link")
    p.add_argument("--store", required=True)
    p.add_argument("--number", required=True)
    p.add_argument("--gateway", default="null", choices=["null", "stripe"])
    p.add_argument("--currency", default="usd")
    p.add_argument("--tax", default="0")
    p.set_defaults(func=cmd_paylink)

    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except SystemExit:
        raise
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
