# Automated Invoicing System

Project 2.4 — generate PDF invoices, email them to customers, track
payments and outstanding dues, with an optional Stripe online-payment
integration.

## What it does

1. Builds an invoice from line items (Decimal-precise money math), a
   customer, optional due date, notes, and tax rate.
2. Renders an injection-safe **PDF invoice** via reportlab.
3. Emails the PDF as an attachment via smtplib (STARTTLS, dry-runnable).
4. **Tracks payments** and computes outstanding balances (dues), persisted
   to a JSON store with atomic writes and idempotency-keyed payments.
5. Optionally creates an online **Stripe checkout** payment link (needs
   `STRIPE_API_KEY` + the `stripe` SDK).

## Install

```bash
python -m pip install -r requirements.txt
# reportlab (PDF), rich(optional)
# optional: pip install stripe  (online payments only)
```

Each project runs as a path-runnable script (folder appended with the
spec number), e.g.:

```bash
cd 2.4_Automated_Invoicing_System
python __main__.py --help
```

## Usage

```bash
# Create an invoice and render its PDF (agrees into db.json)
python __main__.py create --store db.json --number INV-001 \
    --customer "Acme Inc" --email billing@acme.com --address "1 Main St" \
    --line "Consulting 20h" --qty 20 --price 150 --due 2026-10-01 \
    --tax 0.08 --render INV-001.pdf

# List all invoices with paid/due balances
python __main__.py list --store db.json --tax 0.08

# Render an existing invoice again
python __main__.py render --store db.json --number INV-001 --out INV-001.pdf

# Record a payment (idempotency-keyed via --ref)
python __main__.py pay --store db.json --number INV-001 --amount 1500 --ref CH_abc

# Report outstanding balances
python __main__.py due --store db.json --tax 0.08

# Email the invoice (dry-run first; set SMTP_USER/SMTP_PASSWORD for real)
python __main__.py send --store db.json --number INV-001 --dry-run

# Optional online payment link
python __main__.py paylink --store db.json --number INV-001 --gateway null   # offline mock
python __main__.py paylink --store db.json --number INV-001 --gateway stripe # needs STRIPE_API_KEY
```

## Design

- `model.py` — `Customer`, `LineItem`, `Invoice` domain models; `Decimal`
  arithmetic; validation via `InvoiceBuilder`.
- `render.py` — reportlab PDF rendering on the low-level canvas API
  (untrusted text cannot inject rich-text or graphics).
- `store.py` — atomic JSON store; `upsert`, `record_payment`
  (idempotency-aware), `paid_total`, `amount_due`.
- `mailer.py` — smtplib delivery of the PDF attachment with header
  sanitization and dry-run.
- `gateways.py` — `PaymentGateway` abstraction (`NullGateway`, `StripeGateway`).
- `__main__.py` — argparse CLI (`create`, `list`, `render`, `pay`, `due`,
  `send`, `paylink`) with `--json`.

## Security

See [`SECURITY.md`](SECURITY.md). Keywords: Decimal money math (no float
drift), atomic store writes, idempotency-keyed payments, CR/LF-stripped
email headers, literal plain-text PDF rendering (no rich-text injection),
env-only credentials with fast-fail.
