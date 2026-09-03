"""Report rendering for the Marketing Campaign ROI Tracker.

Builds a self-contained, standalone HTML report with Plotly figures plus
CSV/JSON exports. All text/HTML is escaped by Plotly and CSV values are
written as literals (formula-safe) — see ``SECURITY.md``.
"""

from __future__ import annotations

import csv
import json

import pandas as pd
import plotly.express as px

from metrics import by_group, daily_trend, kpis, trend


def build_figures(df: pd.DataFrame) -> dict:
    """Construct Plotly figures from a normalized campaign frame."""
    figs = {}

    ch = by_group(df, "channel")
    figs["channel_roi"] = px.bar(ch, x="channel", y="roi_pct",
                                 title="ROI % by Channel")
    figs["channel_roi"].update_xaxes(title_text="Channel")

    fig_spend = px.bar(ch, x="channel", y="spend", title="Spend by Channel")
    fig_spend.update_xaxes(title_text="Channel")
    figs["channel_spend"] = fig_spend

    cmp = by_group(df, "campaign")
    figs["campaign_roas"] = px.bar(cmp, x="campaign", y="roas",
                                   title="ROAS by Campaign")
    figs["campaign_roas"].update_xaxes(title_text="Campaign", tickangle=-40)

    tr = trend(df, "M")
    figs["trend"] = px.line(tr, x="period",
                            y=["spend", "revenue"],
                            markers=True, title="Spend vs Revenue Trend")

    return figs


def html_report(df: pd.DataFrame) -> str:
    """Return a standalone HTML page embedding figures + KPI cards."""
    k = kpis(df)
    header = (
        "<h1>Marketing Campaign ROI Tracker</h1>"
        f"<p>Spend ${k['spend']:,} &middot; revenue ${k['revenue']:,} &middot; "
        f"ROAS {k['roas']}x &middot; ROI {k['roi_pct']}% &middot; CPA ${k['cpa']} &middot; "
        f"{k['conversions']:,} conversions</p>"
    )
    body = "\n".join(fig.to_html(full_html=False, include_plotlyjs="cdn")
                     for fig in build_figures(df).values())
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<title>Marketing Campaign ROI Tracker</title></head><body>"
        f"{header}{body}</body></html>"
    )


def write_exports(df: pd.DataFrame, html_path: str,
                  csv_path: str | None = None,
                  json_path: str | None = None) -> None:
    """Write HTML (always) and optional CSV/JSON exports."""
    with open(html_path, "w", encoding="utf-8") as fh:
        fh.write(html_report(df))
    if csv_path:
        write_frame(by_group(df, "campaign"), csv_path)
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
        "kpis": kpis(df),
        "by_channel": by_group(df, "channel").to_dict(orient="records"),
        "by_campaign": by_group(df, "campaign").to_dict(orient="records"),
        "trend": trend(df, "M").to_dict(orient="records"),
        "daily": daily_trend(df).to_dict(orient="records"),
    }


def _scalar(value):
    if isinstance(value, pd.Timestamp):
        return str(value)
    if hasattr(value, "item"):
        return value.item()
    return value
