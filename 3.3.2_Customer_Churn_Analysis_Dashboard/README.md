# Customer Churn Analysis Dashboard

Project 3.3.2 — identifies at-risk customers for proactive retention. A
Streamlit dashboard plus a headless Plotly HTML/CSV/JSON report generator,
powered by `pandas`, `plotly` and an optional `scikit-learn` model.

## What it does

1. Loads customer records from a **CSV**, **PostgreSQL** (`CUSTOMERS_DB_URL`),
   or a built-in deterministic **sample** — works out of the box.
2. Scores each customer with a churn probability:
   - **RuleScorer** — a deterministic, dependency-light heuristic (no
     model training needed; explains *why* each customer is flagged).
   - **SklearnModel** — an optional `scikit-learn` logistic-regression
     classifier trained on the encoded features.
3. Computes churn rate, at-risk customer list, risk bands, and churn
   breakdowns by contract and payment method.
4. Renders an interactive **Streamlit** dashboard with probability /
   contract filters, and a **standalone HTML report** plus CSV/JSON
   exports via a headless CLI.

## Install

```bash
python -m pip install -r requirements.txt
# pandas, plotly, streamlit
# optional: scikit-learn (SklearnModel), SQLAlchemy + Postgres driver
```

Headless CLI (path-runnable — folder carries the spec number):

```bash
cd 3.3.2_Customer_Churn_Analysis_Dashboard
python __main__.py --help
```

Interactive dashboard:

```bash
cd 3.3.2_Customer_Churn_Analysis_Dashboard
streamlit run app.py
```

## Usage

```bash
# Churn summary (rule scorer, built-in sample)
python __main__.py summary
python __main__.py summary --json

# List the top at-risk customers with reasons
python __main__.py score --limit 10

# Use a scikit-learn model instead
python __main__.py summary --scorer sklearn

# Use your own customer CSV
python __main__.py summary --csv customers.csv --scorer sklearn

# Render the full HTML report + at-risk CSV + metrics JSON
python __main__.py report --out churn.html \
    --csv customers.csv --csv-out atrisk.csv --json-out metrics.json
```

## Design

- `data.py` — source selection (CSV / DB / sample) and normalization
  (contract/payment vocabularies, boolean demos, numeric coercion).
- `features.py` — numeric feature encoding for sklearn (fixed category
  vocabularies, no dynamic string interpretation).
- `model.py` — `RuleScorer` and `SklearnModel` behind one score interface
  with explainable `reason` output.
- `analytics.py` — churn rate, at-risk list, segment breakdowns, risk
  bands (pure, testable).
- `report.py` — Plotly HTML report + formula-safe CSV/JSON exports.
- `app.py` — Streamlit interactive dashboard.
- `__main__.py` — headless CLI (`summary`, `score`, `report`).

## Security

See [`SECURITY.md`](SECURITY.md). Keywords: fixed category vocabularies
(no injection into feature/model code), formula-safe CSV output, escaped
HTML, env-only DB credentials with fast-fail, no server-side requests from
untrusted data.
