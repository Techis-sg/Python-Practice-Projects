"""Headless CLI for the Marketing Campaign ROI Tracker.

Computes campaign ROI/ROAS/CPA, and generates a standalone Plotly HTML
report plus CSV/JSON exports — no browser or live server required. The
interactive dashboards live in ``app.py`` (Streamlit) and ``dash_app.py``
(Dash).

Subcommands:

* ``summary`` — headline ROI KPIs (``--json`` supported).
* ``report``  — render the HTML report plus optional CSV/JSON exports.
* ``fetch``   — dry-run of the Google/Meta Ads API seam (no credentials).
"""

from __future__ import annotations

import argparse
import json
import sys

from data import AdsApiFetcher, load_campaigns
from metrics import by_group, kpis
from report import write_exports

__version__ = "0.1.0"


def _load(args):
    return load_campaigns(csv_path=args.csv, days=args.days)


def cmd_summary(args) -> int:
    df = _load(args)
    k = kpis(df)
    if args.json:
        print(json.dumps(k, indent=2))
    else:
        print(f"Spend: ${k['spend']:,}")
        print(f"Revenue: ${k['revenue']:,}")
        print(f"ROAS: {k['roas']}x | ROI: {k['roi_pct']}% | CPA: ${k['cpa']}")
        print(f"Conversions: {k['conversions']:,} | CTR: {k['ctr']}%")
        print("Top channel by spend:")
        for r in by_group(df, "channel").head(3).itertuples(index=False):
            r = r._asdict()
            print(f"  {r['channel']:<10} spend=${r['spend']:,.0f} "
                  f"ROAS={r['roas']} ROI={r['roi_pct']}%")
    return 0


def cmd_report(args) -> int:
    df = _load(args)
    write_exports(df, args.out, csv_path=args.csv_out, json_path=args.json_out)
    print(f"Report written: {args.out}")
    if args.csv_out:
        print(f"CSV written: {args.csv_out}")
    if args.json_out:
        print(f"JSON written: {args.json_out}")
    return 0


def cmd_fetch(args) -> int:
    fetched = AdsApiFetcher().fetch(source=args.source, days=args.days)
    k = kpis(fetched)
    print(f"[dry-run] Fetched {len(fetched):,} rows "
          f"for source={args.source!r} (no live API call made)")
    print(f"Spend ${k['spend']:,} | revenue ${k['revenue']:,} | "
          f"ROAS {k['roas']}x | ROI {k['roi_pct']}%")
    if args.json:
        print(json.dumps(k, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="3.3.3_Marketing_Campaign_ROI_Tracker",
        description="Marketing Campaign ROI Tracker CLI.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("summary", help="print headline ROI KPIs")
    p.add_argument("--csv", help="input campaign CSV")
    p.add_argument("--days", type=int, default=180)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_summary)

    p = sub.add_parser("report", help="render HTML report + exports")
    p.add_argument("--csv", help="input campaign CSV")
    p.add_argument("--days", type=int, default=180)
    p.add_argument("--out", default="roi_report.html")
    p.add_argument("--csv-out", help="export campaign table to CSV")
    p.add_argument("--json-out", help="export metrics to JSON")
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("fetch", help="dry-run the ads API seam")
    p.add_argument("--source", default="ads", help="ads source name")
    p.add_argument("--days", type=int, default=90)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_fetch)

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
