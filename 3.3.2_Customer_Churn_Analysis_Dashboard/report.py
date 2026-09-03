"""Report rendering for the Customer Churn Analysis Dashboard.

Builds a self-contained, standalone HTML report with Plotly figures, plus
CSV/JSON exports. All text/HTML is escaped by Plotly and CSV values are
written as literals (formula-safe) — see ``SECURITY.md``.
"""

from __future__ import annotations

import csv
import json

import pandas as pd
import plotly.express as px

from analytics import at_risk_list, by, risk_bands, sample_flagged, summary


def build_figures(df: pd.DataFrame) -> dict:
    """Construct Plotly figures from a scored frame."""
    figs = {}

    by_contract = by(df, "contract_type")
    figs["contract"] = px.bar(by_contract, x="contract_type", y="churn_rate",
                              title="Churn Rate by Contract")
    figs["contract"].update_xaxes(title_text="Contract")

    by_pay = by(df, "payment_method")
    figs["payment"] = px.bar(by_pay, x="payment_method", y="churn_rate",
                             title="Churn Rate by Payment Method")
    figs["payment"].update_xaxes(title_text="Payment Method")

    bands = risk_bands(df)
    figs["risk_bands"] = px.bar(bands, x="band", y="count",
                                title="Risk Distribution")

    fig_tenure = px.histogram(df, x="tenure_months",
                              color=df["churned"].map({0: "active", 1: "churned"}),
                              barmode="overlay",
                              title="Tenure Distribution by Churn",
                              labels={"churned": "Status"})
    figs["tenure"] = fig_tenure

    return figs


def html_report(df: pd.DataFrame) -> str:
    """Return a standalone HTML page embedding figures + summary cards."""
    s = summary(df)
    header = (
        "<h1>Customer Churn Analysis</h1>"
        f"<p>{s['customers']:,} customers &middot; churn rate "
        f"{s['churn_rate']}% &middot; {s['at_risk']:,} at risk "
        f"({s['at_risk_pct']}%) &middot; avg probability {s['avg_prob']}</p>"
    )
    body = "\n".join(fig.to_html(full_html=False, include_plotlyjs="cdn")
                     for fig in build_figures(df).values())
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<title>Customer Churn Analysis Dashboard</title></head><body>"
        f"{header}{body}</body></html>"
    )


def write_exports(df: pd.DataFrame, html_path: str,
                  csv_path: str | None = None,
                  json_path: str | None = None) -> None:
    """Write HTML (always) and optional CSV/JSON exports."""
    with open(html_path, "w", encoding="utf-8") as fh:
        fh.write(html_report(df))
    if csv_path:
        write_frame(at_risk_list(df, 200), csv_path)
    if json_path:
        with open(json_path, "w", encoding="utf-8") as fh:
            json.dump(metric_json(df), fh, indent=2)


def write_frame(frame: pd.DataFrame, path: str) -> None:
    """Write a DataFrame to CSV (literal values, no formula injection)."""
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow([str(c) for c in frame.columns])
        for row in frame.itertuples(index=False):
            writer.writerow([_scalar(v) for v in row])


def metric_json(df: pd.DataFrame) -> dict:
    """JSON-safe metric bundle for analytic consumers."""
    return {
        "summary": summary(df),
        "by_contract": by(df, "contract_type").to_dict(orient="records"),
        "by_payment": by(df, "payment_method").to_dict(orient="records"),
        "risk_bands": risk_bands(df).to_dict(orient="records"),
        "top_at_risk": sample_flagged(df, 20),
    }


def _scalar(value):
    if isinstance(value, pd.Timestamp):
        return str(value)
    if hasattr(value, "item"):
        return value.item()
    return value
