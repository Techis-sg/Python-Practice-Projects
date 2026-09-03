"""Headless CLI for the Customer Churn Analysis Dashboard.

Scores customers, prints churn summaries, and generates a standalone
Plotly HTML report plus CSV/JSON exports — no browser or live server
required. The interactive dashboards live in ``app.py`` (Streamlit).

Subcommands:

* ``score``   — score customers with a scorer and list top at-risk rows.
* ``summary`` — print churn summary metrics (``--json`` supported).
* ``report``  — render the HTML report plus optional CSV/JSON exports.
"""

from __future__ import annotations

import argparse
import json
import sys

from analytics import at_risk_list, summary
from data import load_customers
from model import RuleScorer, SklearnModel, score_column
from report import write_exports

__version__ = "0.1.0"


def _build_scorer(args):
    if args.scorer == "sklearn":
        return SklearnModel().fit(load_customers(csv_path=args.csv, sample_n=args.n))
    return RuleScorer()


def _scored(args):
    df = load_customers(csv_path=args.csv, sample_n=args.n)
    return score_column(df, _build_scorer(args))


def cmd_summary(args) -> int:
    df = _scored(args)
    s = summary(df)
    if args.json:
        print(json.dumps(s, indent=2))
    else:
        print(f"Customers: {s['customers']:,}")
        print(f"Churn rate: {s['churn_rate']}% ({s['churned']:,} churned)")
        print(f"At risk: {s['at_risk']:,} ({s['at_risk_pct']}%)")
        print(f"Avg probability: {s['avg_prob']}")
    return 0


def cmd_score(args) -> int:
    df = _scored(args)
    cols = [c for c in ["customer_id", "churn_prob", "at_risk", "tenure_months",
                        "contract_type", "support_tickets", "reason"]
            if c in df.columns]
    rows = df[cols].sort_values("churn_prob", ascending=False).head(args.limit)
    if args.json:
        print(json.dumps(rows.to_dict(orient="records"), indent=2))
        return 0
    for r in rows.itertuples(index=False):
        r = r._asdict()
        print(f"{r['customer_id']:<8} prob={r['churn_prob']:.3f} "
              f"risk={'YES' if r['at_risk'] else 'no '} "
              f"tenure={r.get('tenure_months','-'):<4} "
              f"contract={r.get('contract_type','-'):<15} {r.get('reason','')}")
    return 0


def cmd_report(args) -> int:
    df = _scored(args)
    write_exports(df, args.out, csv_path=args.csv_out, json_path=args.json_out)
    print(f"Report written: {args.out}")
    if args.csv_out:
        print(f"CSV written: {args.csv_out}")
    if args.json_out:
        print(f"JSON written: {args.json_out}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="3.3.2_Customer_Churn_Analysis_Dashboard",
        description="Customer Churn Analysis Dashboard CLI.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    for name, fn, help_txt in (
        ("summary", cmd_summary, "print churn summary"),
        ("score", cmd_score, "list top at-risk customers"),
        ("report", cmd_report, "render HTML report + exports"),
    ):
        p = sub.add_parser(name, help=help_txt)
        p.add_argument("--csv", help="input customer CSV")
        p.add_argument("--n", type=int, default=2000, help="sample size")
        p.add_argument("--scorer", default="rule", choices=["rule", "sklearn"])
        p.add_argument("--json", action="store_true")
        p.add_argument("--limit", type=int, default=10)
        p.add_argument("--out", default="churn_report.html")
        p.add_argument("--csv-out", help="export at-risk list to CSV")
        p.add_argument("--json-out", help="export metrics to JSON")
        p.set_defaults(func=fn)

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
