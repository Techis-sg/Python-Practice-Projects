"""Marketing campaign ROI / ROAS / CPA computation.

Pure, side-effect-free metrics over a normalized campaign frame with
columns ``spend``, ``impressions``, ``clicks``, ``conversions`` and
``attributed_revenue`` (see :mod:`data`). Produces headline KPIs, channel
and campaign breakdowns, and daily trends. All monetary arithmetic uses
``Decimal``-style rounding at the aggregate step to avoid float drift in
reported figures.
"""

from __future__ import annotations

import pandas as pd


def kpis(df: pd.DataFrame) -> dict:
    """Headline campaign performance metrics."""
    if df.empty:
        return {"spend": 0.0, "revenue": 0.0, "roas": 0.0, "roi_pct": 0.0,
                "conversions": 0, "cpa": 0.0, "clicks": 0, "impressions": 0,
                "ctr": 0.0, "conversion_rate": 0.0}
    spend = round(float(df["spend"].sum()), 2)
    revenue = round(float(df["attributed_revenue"].sum()), 2)
    conversions = int(df["conversions"].sum())
    clicks = int(df["clicks"].sum())
    impressions = int(df["impressions"].sum())
    roas = round(revenue / spend, 2) if spend else 0.0
    roi_pct = round((revenue - spend) / spend * 100, 2) if spend else 0.0
    cpa = round(spend / conversions, 2) if conversions else 0.0
    ctr = round(clicks / impressions * 100, 2) if impressions else 0.0
    conv_rate = round(conversions / clicks * 100, 2) if clicks else 0.0
    return {"spend": spend, "revenue": revenue, "roas": roas,
            "roi_pct": roi_pct, "conversions": conversions, "cpa": cpa,
            "clicks": clicks, "impressions": impressions, "ctr": ctr,
            "conversion_rate": conv_rate}


def by_group(df: pd.DataFrame, group: str) -> pd.DataFrame:
    """ROI/ROAS/CPA per ``group`` (channel or campaign)."""
    g = df.groupby(group)
    res = g.agg(
        spend=("spend", "sum"),
        revenue=("attributed_revenue", "sum"),
        conversions=("conversions", "sum"),
        clicks=("clicks", "sum"),
        impressions=("impressions", "sum"),
    ).reset_index()
    res["roas"] = _ratio(res["revenue"], res["spend"], 2)
    res["roi_pct"] = _pct(res["revenue"] - res["spend"], res["spend"], 2)
    res["cpa"] = _ratio(res["spend"], res["conversions"], 2)
    res["ctr"] = _pct(res["clicks"], res["impressions"], 2)
    return res.sort_values("spend", ascending=False)


def trend(df: pd.DataFrame, freq: str = "M") -> pd.DataFrame:
    """Daily/monthly spend, revenue, ROAS trend."""
    out = df.copy()
    out["period"] = out["date"].dt.to_period(freq).astype(str)
    g = out.groupby("period")
    res = g.agg(
        spend=("spend", "sum"),
        revenue=("attributed_revenue", "sum"),
        conversions=("conversions", "sum"),
    ).reset_index()
    res["roas"] = _ratio(res["revenue"], res["spend"], 2)
    return res.sort_values("period")


def daily_trend(df: pd.DataFrame) -> pd.DataFrame:
    """Daily spend/revenue/ROAS trend (for charts)."""
    return trend(df, "D")


def _ratio(numerator: pd.Series, denominator: pd.Series, ndigits: int) -> pd.Series:
    """Element-wise safe ratio (0 when denominator is 0), rounded."""
    denom = denominator.replace(0, pd.NA)
    ratio = (numerator / denom).fillna(0.0)
    return ratio.round(ndigits)


def _pct(numerator: pd.Series, denominator: pd.Series, ndigits: int) -> pd.Series:
    """Element-wise percentage (100 * numerator/denominator), 0 when 0."""
    ratio = _ratio(numerator, denominator, ndigits + 4)
    return (ratio * 100).round(ndigits)
