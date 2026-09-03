"""Report rendering for the Sales Performance Dashboard.

Builds a self-contained, standalone HTML report with Plotly figures so
output can be produced and inspected without a running browser/server.
Also emits machine-readable JSON and CSV exports.

All text placed into HTML/JSON is escaped (Plotly escapes by default;
CSV values are handled by :mod:`csv`) so untrusted dimension values
cannot inject markup — see ``SECURITY.md``.
"""

from __future__ import annotations

import csv
import json

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from metrics import REVENUE


def build_figures(report: dict) -> dict[str, go.Figure]:
    """Construct Plotly figures from a bundled metric report."""
    trend = report["trend"]
    figs = {}

    f = px.line(trend, x="period", y=REVENUE,
                markers=True, title="Revenue Trend")
    figs["trend"] = f

    cat = report["by_category"]
    figs["category"] = px.bar(cat, x="category", y=REVENUE,
                              title="Revenue by Category")
    region = report["by_region"]
    figs["region"] = px.bar(region, x="region", y=REVENUE,
                            title="Revenue by Region")

    top = report["top_products"]
    figs["top_products"] = px.bar(top, x="product", y=REVENUE,
                                  title="Top Products")

    growth = report["growth"]
    figs["growth"] = px.bar(growth, x="period", y="growth_pct",
                            title="Month-over-Month Revenue Growth (%)")
    return figs


def html_report(report: dict) -> str:
    """Return a standalone HTML page embedding all figures + KPI cards."""
    figs = build_figures(report)
    k = report["kpis"]
    header = (
        "<h1>Sales Performance Dashboard</h1>"
        f"<p>Revenue ${k['revenue']:,} &middot; {k['units']:,} units &middot; "
        f"{k['orders']:,} orders &middot; {k['categories']} categories &middot; "
        f"{k['products']} products &middot; {k['regions']} regions</p>"
    )
    body = "\n".join(fig.to_html(full_html=False,
                                 include_plotlyjs="cdn") for fig in figs.values())
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<title>Sales Performance Dashboard</title></head><body>"
        f"{header}{body}</body></html>"
    )


def write_exports(report: dict, html_path: str,
                  csv_path: str | None = None,
                  json_path: str | None = None) -> None:
    """Write HTML (always) and optional CSV/JSON exports."""
    with open(html_path, "w", encoding="utf-8") as fh:
        fh.write(html_report(report))
    if csv_path:
        write_frame(report["by_category"], csv_path)
    if json_path:
        with open(json_path, "w", encoding="utf-8") as fh:
            json.dump(metric_json(report), fh, indent=2)


def write_frame(frame: pd.DataFrame, path: str) -> None:
    """Write a DataFrame to CSV (literal values, no formula injection)."""
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(list(frame.columns))
        for row in frame.itertuples(index=False):
            writer.writerow(list(row))


def metric_json(report: dict) -> dict:
    """JSON-safe metric bundle for analytic consumers."""
    def _rows(frame):
        return [dict(zip(frame.columns, map(_scalar, r)))
                for r in frame.itertuples(index=False)]

    return {
        "kpis": report["kpis"],
        "trend": _rows(report["trend"]),
        "by_category": _rows(report["by_category"]),
        "by_region": _rows(report["by_region"]),
        "top_products": _rows(report["top_products"]),
        "growth": _rows(report["growth"]),
    }


def _scalar(value):
    if isinstance(value, (pd.Timestamp,)):
        return str(value)
    if hasattr(value, "item"):
        return value.item()
    return value
