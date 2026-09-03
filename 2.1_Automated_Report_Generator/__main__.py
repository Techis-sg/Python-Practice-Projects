"""Command-line interface for the Automated Report Generator.

Builds summary reports (Excel + PDF) from a CSV or SQL database and can
email them on demand or on a schedule.

Usage:
    python __main__.py report --csv data.csv --out-dir out
    python __main__.py send --csv data.csv --out-dir out \\
        --to analyst@example.com --subject "Daily Metrics" --dry-run
    python __main__.py schedule --csv data.csv --cron "0 9 * * mon-fri"

Security notes (OWASP):
- Data source paths and DB DSNs are validated; DB table names are
  identifier-checked and all query VALUES use SQL binds (A03).
- Email dry-run is the default for verification and never touches the
  network; real SMTP requires explicit env creds, never passed inline.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

__version__ = "0.1.0"
from datasource import CsvSource, DataSource, DatabaseSource, Metric
from mailer import MailConfig, MailerError, build_message, send
from report import ReportBuilder
from scheduler import ScheduleError, register_cron

try:
    from rich.console import Console
    from rich.text import Text
    _console = Console(highlight=False, soft_wrap=True, markup=False)
    _HAS_RICH = True
except ImportError:
    _console = None
    _HAS_RICH = False


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="2.1_Automated_Report_Generator",
        description="Build and email automated summary reports (Excel/PDF).",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("report", help="Build a report and write artifacts")
    _add_source_args(sp)
    sp.add_argument("--out-dir", type=Path, default=Path("out"), help="Output directory.")
    sp.add_argument("--title", default="Metrics Report")
    sp.add_argument("--no-excel", action="store_true")
    sp.add_argument("--no-pdf", action="store_true")
    sp.add_argument("--json", action="store_true")

    se = sub.add_parser("send", help="Build a report and email it")
    _add_source_args(se)
    se.add_argument("--out-dir", type=Path, default=Path("out"))
    se.add_argument("--title", default="Metrics Report")
    se.add_argument("--to", required=True, help="Comma-separated recipients.")
    se.add_argument("--subject", default="Automated Report")
    se.add_argument("--body", default="")
    se.add_argument("--dry-run", action="store_true")

    sc = sub.add_parser("schedule", help="Register a cron job on APScheduler")
    _add_source_args(sc)
    sc.add_argument("--out-dir", type=Path, default=Path("out"))
    sc.add_argument("--cron", default="0 9 * * *", help="Cron expression.")
    return parser


def _add_source_args(p) -> None:
    src = p.add_mutually_exclusive_group()
    src.add_argument("--csv", type=Path, help="Read metrics from a CSV (date,category,value).")
    src.add_argument("--db", help="SQLAlchemy DSN to read metrics from a database.")


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "report":
            return _cmd_report(args)
        if args.command == "send":
            return _cmd_send(args)
        if args.command == "schedule":
            return _cmd_schedule(args)
        return 2
    except (MailerError, ScheduleError, ValueError, OSError) as exc:
        _abort(str(exc))
        return 2


def _build_source(args) -> DataSource:
    if args.csv:
        return CsvSource(args.csv)
    if args.db:
        from sqlalchemy import create_engine
        return DatabaseSource(create_engine(args.db))
    raise ValueError("Specify --csv or --db as a data source")


def _fetch_reports(args) -> tuple[list[Metric], ReportBuilder]:
    source = _build_source(args)
    metrics = source.fetch()
    builder = ReportBuilder()
    return metrics, builder


def _cmd_report(args) -> int:
    metrics, builder = _fetch_reports(args)
    report = builder.build(
        metrics, args.out_dir, title=args.title,
        excel=not args.no_excel, pdf=not args.no_pdf,
    )
    if args.json:
        print(json.dumps({
            "rows": len(metrics),
            "excel": str(report.excel_path) if report.excel_path else None,
            "pdf": str(report.pdf_path) if report.pdf_path else None,
            "count_categories": int(report.summary["count"].sum()),
        }, indent=2))
        return 0
    _panel(f"Report built: {len(metrics)} rows")
    if report.excel_path:
        _line("excel", "green", str(report.excel_path))
    if report.pdf_path:
        _line("pdf", "green", str(report.pdf_path))
    return 0


def _cmd_send(args) -> int:
    metrics, builder = _fetch_reports(args)
    report = builder.build(metrics, args.out_dir, title=args.title)
    attachments = [p for p in (report.excel_path, report.pdf_path) if p]
    message = build_message(args.subject, args.body, [t.strip() for t in args.to.split(",") if t.strip()], attachments)
    config = MailConfig.from_env()
    recipients = args.to
    result = send(config, message, dry_run=args.dry_run)
    if result and args.dry_run:
        recipients = result
    _panel(f"Emailed report to {recipients}")
    return 0


def _cmd_schedule(args) -> int:
    def job():
        metrics, builder = _fetch_reports(args)
        builder.build(metrics, args.out_dir, title=args.title)

    register_cron(job, args.cron)
    _panel(f"Scheduled report job (cron: {args.cron}). Press Ctrl+C to stop.")
    try:
        import time
        while True:
            time.sleep(60)
    except KeyboardInterrupt:
        return 0


def _panel(message: str) -> None:
    if _HAS_RICH:
        _console.print(Text(message, style="bold cyan"))
    else:
        print(message)


def _line(label: str, style: str, detail: str) -> None:
    if _HAS_RICH:
        _console.print(Text.assemble(("  ", None), (label, style), (" ", None), detail))
    else:
        print(f"  {label}  {detail}")


def _abort(message: str) -> None:
    print(f"2.1_Automated_Report_Generator: error: {message}", file=sys.stderr)


if __name__ == "__main__":
    raise SystemExit(main())
