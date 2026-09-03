# Automated Report Generator

Project 2.1 — pull metrics from a database (or CSV), build a summary
report (Excel + PDF), and email it to recipients, on demand or on a
schedule.

## What it does

1. Reads metrics (`date`, `category`, `value`) from a **SQL database**
   (SQLAlchemy 2.0) or a local **CSV**.
2. Aggregates into a per-category summary (count, total, average,
   min/max) with a grand total row.
3. Renders **Excel** (pandas + openpyxl) and **PDF** (reportlab).
4. Emails the artifacts via **smtplib** (STARTTLS), with a safe
   `--dry-run`.
5. Can register the whole job on an **APScheduler** cron.

## Install

```bash
python -m pip install -r requirements.txt
# SQLAlchemy, pandas, openpyxl, reportlab, APScheduler, rich(optional)
```

Python 3.9+ compatible; verified on 3.14.

## Usage

```bash
# Build a report from a CSV into ./out
python __main__.py report --csv data.csv --out-dir out

# Build from a SQL database
python __main__.py report --db "postgresql://u:p@host/db" --out-dir out

# Build and email (dry-run: validates without sending)
python __main__.py send --csv data.csv --out-dir out \
    --to analyst@example.com --subject "Daily Metrics" --dry-run

# Email for real (requires SMTP_USER/SMTP_PASSWORD env vars)
python __main__.py send --csv data.csv --out-dir out --to analyst@example.com

# Run on a schedule
python __main__.py schedule --csv data.csv --cron "0 9 * * mon-fri"
```

The database source expects a table with columns `report_date`,
`category`, `value` (configurable name, validated as a safe identifier).

### Data source

| Flag | Source |
|------|--------|
| `--csv PATH` | CSV with `date,category,value` columns. |
| `--db DSN` | SQLAlchemy connection URL (e.g. `sqlite:///metrics.db`). |

`--csv` and `--db` are mutually exclusive.

## Design

- `datasource.py` — `DataSource` ABC with `DatabaseSource` (SQLAlchemy)
  and `CsvSource` implementations (dependency inversion).
- `report.py` — `ReportBuilder`: aggregation + Excel/PDF rendering.
- `mailer.py` — `MailConfig`/`build_message`/`send` (smtplib, dry-run).
- `scheduler.py` — APScheduler cron registration.
- `__main__.py` — argparse CLI with `--json` output.

All modules are Python 3.9+ compatible and follow SOLID separation.

## Security

See [`SECURITY.md`](SECURITY.md). Highlights: SQL values use parameterized
binds and the table name is identifier-validated (A03); PDF text is
escaped (A03); SMTP credentials come from the environment only and are
never logged (A02); sending is dry-runnable and gated on explicit
credentials (A07).
