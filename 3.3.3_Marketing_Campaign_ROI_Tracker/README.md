# Marketing Campaign ROI Tracker (3.3.3)

A production-grade marketing campaign ROI tracker that computes spend,
attributed revenue, ROAS, ROI %, CPA, CTR and conversion rate across
channels and campaigns — exposed as a Streamlit dashboard, an equivalent
Dash dashboard, and a headless CLI that renders a standalone Plotly HTML
report plus CSV/JSON exports.

## Features

- **Headline ROI KPIs** — spend, revenue, ROAS, ROI %, CPA, CTR, conversion
  rate, computed from pure functions in `metrics.py`.
- **Breakdowns** — ROI/ROAS/CPA per channel and per campaign, plus daily and
  monthly spend-vs-revenue trends.
- **Data sources** — CSV file, PostgreSQL via `CAMPAIGNS_DB_URL`, or a
  built-in deterministic sample (no credentials needed).
- **Ads API seam** — a dry-run `AdsApiFetcher` (`data.AdsApiFetcher`) that
  returns a deterministic payload for Google/Meta-style sources without a
  network call; a real integration replaces `fetch()` with an authenticated
  call.
- **Security** — OWASP-aware: formula-injection-safe CSV export, escaped
  HTML/Plotly, no secrets in code, fail-fast DB/API errors.

## Quick start

```bash
pip install -r requirements.txt
```

Headless CLI (no browser required):

```bash
# Summary KPIs
python 3.3.3_Marketing_Campaign_ROI_Tracker/__main__.py summary
python 3.3.3_Marketing_Campaign_ROI_Tracker/__main__.py summary --json

# Standalone report + exports
python 3.3.3_Marketing_Campaign_ROI_Tracker/__main__.py report \
  --out roi_report.html --csv-out campaign.csv --json-out metrics.json

# Dry-run the Google/Meta Ads API seam (no credentials)
python 3.3.3_Marketing_Campaign_ROI_Tracker/__main__.py fetch --source google_ads
```

Interactive dashboards:

```bash
streamlit run 3.3.3_Marketing_Campaign_ROI_Tracker/app.py      # Streamlit
python 3.3.3_Marketing_Campaign_ROI_Tracker/dash_app.py        # Dash
```

Supply your own data with a CSV (path to a file with
`campaign,channel,date,impressions,clicks,conversions,spend,attributed_revenue`
columns) or set `CAMPAIGNS_DB_URL` to a PostgreSQL connection string.

## Project layout

| Module | Purpose |
|--------|---------|
| `data.py` | CSV / PostgreSQL / sample loading + dry-run Ads API seam (`AdsApiFetcher`) |
| `metrics.py` | Pure ROI/ROAS/CPA/CTR computation (`kpis`, `by_group`, `trend`) |
| `report.py` | Standalone Plotly HTML report + CSV/JSON exports (`write_exports`) |
| `app.py` | Streamlit interactive dashboard |
| `dash_app.py` | Dash alternative dashboard |
| `__main__.py` | Headless CLI (`summary`, `report`, `fetch`) |

## Dependencies

- `pandas` — normalized data frame handling and aggregation.
- `plotly` — interactive figures and standalone HTML report.
- `streamlit` — primary interactive dashboard.
- `dash` — alternative dashboard (per spec's Dash stack).
- `numpy` — deterministic sample generation.
- `SQLAlchemy` — optional PostgreSQL source (only imported when used).

## Security

See `SECURITY.md` for OWASP Top 10 coverage details.
