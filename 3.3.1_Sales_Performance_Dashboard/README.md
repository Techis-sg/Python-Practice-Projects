# Sales Performance Dashboard

Project 3.3.1 — real-time visibility into revenue trends for leadership.
A dashboard (Streamlit) plus a headless Plotly HTML/CSV/JSON report
generator, powered by `pandas` + `Plotly`.

## What it does

1. Loads sales data from a **CSV**, a **PostgreSQL** database
   (`SALES_DB_URL`), or a built-in deterministic **sample** — works out of
   the box with no credentials.
2. Computes headline KPIs (revenue, units, orders, avg order value) plus
   breakdowns by category, region, and product, and month-over-month
   growth.
3. Renders an interactive **Streamlit** dashboard (`app.py`) with date /
   category / region filters.
4. Generates a **standalone HTML report** and CSV/JSON exports via a
   headless CLI — no browser or live server required.

## Install

```bash
python -m pip install -r requirements.txt
# streamlit, plotly, pandas
# optional: SQLAlchemy (+ a Postgres driver) for SALES_DB_URL
```

Headless CLI (path-runnable script — folder carries the spec number):

```bash
cd 3.3.1_Sales_Performance_Dashboard
python __main__.py --help
```

Interactive dashboard:

```bash
cd 3.3.1_Sales_Performance_Dashboard
streamlit run app.py
```

## Usage

```bash
# Headline KPIs (built-in sample data)
python __main__.py kpis
python __main__.py kpis --json

# Use your own sales CSV
python __main__.py kpis --csv sales.csv

# Render the full HTML report + exports (from CSV, DB, or sample)
python __main__.py report --out report.html \
    --csv sales.csv --csv-out category.csv --json-out metrics.json

# Point at a PostgreSQL database instead
export SALES_DB_URL="postgresql+psycopg2://user:pass@host/db"
python __main__.py report --out report.html
```

## Design

- `data.py` — source selection (CSV / DB env / sample) and normalization.
- `metrics.py` — pure, side-effect-free computation (KPIs, trend, category
  / region / product breakdown, growth) — easily unit-testable.
- `report.py` — Plotly figures; standalone HTML, CSV (formula-safe) and
  JSON exports.
- `app.py` — Streamlit interactive dashboard wiring the metric layer.
- `__main__.py` — headless CLI (`report`, `kpis`) with `--json`.

## Security

See [`SECURITY.md`](SECURITY.md). Keywords: formula-injection-safe CSV
output, escaped HTML (no markup injection from hostile dimension values),
no server-side requests from untrusted input, env-only DB credentials with
fast-fail.
