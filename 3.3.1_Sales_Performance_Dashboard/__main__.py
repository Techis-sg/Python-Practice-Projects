"""Headless CLI for the Sales Performance Dashboard.

Generates a standalone Plotly HTML report (and optional CSV/JSON exports)
from sales data — no browser or live server required. The interactive
dashboards live in ``app.py`` (Streamlit).

Subcommands:

* ``report`` — render the HTML report plus optional CSV/JSON exports.
* ``kpis``   — print headline KPIs (``--json`` supported).
"""

from __future__ import annotations

import argparse
import json
import sys

from data import load_sales
from metrics import kpis
from report import html_report, metric_json, write_exports

__version__ = "0.1.0"


def _load(args):
    return load_sales(csv_path=args.csv, sample_days=args.days)


def cmd_report(args) -> int:
    df = _load(args)
    report = _build_report(df)
    csv_path = args.csv_out
    json_path = args.json_out
    write_exports(report, args.out, csv_path=csv_path, json_path=json_path)
    print(f"Report written: {args.out}")
    if csv_path:
        print(f"CSV written: {csv_path}")
    if json_path:
        print(f"JSON written: {json_path}")
    return 0


def cmd_kpis(args) -> int:
    from metrics import add_revenue
    df = add_revenue(_load(args))
    stats = kpis(df)
    if args.json:
        print(json.dumps(stats, indent=2))
    else:
        print(f"Revenue: ${stats['revenue']:,}")
        print(f"Units: {stats['units']:,}")
        print(f"Orders: {stats['orders']:,}")
        print(f"Avg order value: ${stats['avg_order_value']:,}")
        print(f"Categories/Products/Regions: "
              f"{stats['categories']}/{stats['products']}/{stats['regions']}")
    return 0


def _build_report(df):
    from metrics import add_revenue, build_reporter
    reporter = build_reporter()
    return reporter(add_revenue(df))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="3.3.1_Sales_Performance_Dashboard",
        description="Sales Performance Dashboard CLI (Plotly HTML report).",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("report", help="render the HTML report + exports")
    p.add_argument("--out", default="sales_report.html")
    p.add_argument("--csv", help="input sales CSV (else DB or built-in sample)")
    p.add_argument("--csv-out", help="export category table to CSV")
    p.add_argument("--json-out", help="export metrics to JSON")
    p.add_argument("--days", type=int, default=730, help="sample days")
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("kpis", help="print headline KPIs")
    p.add_argument("--csv", help="input sales CSV")
    p.add_argument("--days", type=int, default=730)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_kpis)

    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
