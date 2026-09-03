"""Sales performance metrics.

Pure, dependency-light computation over a normalized sales DataFrame.
Kept side-effect free so it is trivially unit-testable and reusable by
both the Streamlit dashboard (``app.py``) and the headless CLI
(``__main__.py``).

Expected input columns: ``date`` (datetime64), ``category``,
``product``, ``region``, ``units`` (numeric), ``unit_price`` (numeric).
Revenue is derived as ``units * unit_price``.
"""

from __future__ import annotations

import pandas as pd

from typing import Callable

REVENUE = "revenue"


def add_revenue(df: pd.DataFrame) -> pd.DataFrame:
    """Return a copy with a computed ``revenue`` column."""
    out = df.copy()
    out[REVENUE] = pd.to_numeric(out["units"]) * pd.to_numeric(out["unit_price"])
    return out


def kpis(df: pd.DataFrame) -> dict:
    """Total revenue, units, order count, and per-order average value."""
    if df.empty:
        return {"revenue": 0.0, "units": 0, "orders": 0, "avg_order_value": 0.0,
                "categories": 0, "products": 0, "regions": 0}
    rev = float(df[REVENUE].sum())
    units = int(df["units"].sum())
    orders = int(len(df))
    return {
        "revenue": round(rev, 2),
        "units": units,
        "orders": orders,
        "avg_order_value": round(rev / orders, 2) if orders else 0.0,
        "categories": int(df["category"].nunique()),
        "products": int(df["product"].nunique()),
        "regions": int(df["region"].nunique()),
    }


def revenue_by(df: pd.DataFrame, group: str, freq: str | None = None) -> pd.DataFrame:
    """Aggregate ``revenue`` by a column (and optional date ``freq``).

    Args:
        df: Sales frame (must include ``date`` when ``freq`` is set).
        group: Column to group by (e.g. ``category``).
        freq: Optional pandas frequency string (``M``, ``D``, etc.).

    Returns:
        A frame with the group (and period) plus total ``revenue``,
        sorted descending by revenue.
    """
    grp = df.copy()
    keys = [group]
    if freq:
        grp["period"] = grp["date"].dt.to_period(freq).astype(str)
        keys = ["period", group]
    agg = grp.groupby(keys, as_index=False)[REVENUE].sum()
    return agg.sort_values(REVENUE, ascending=False)


def trend(df: pd.DataFrame, freq: str = "M") -> pd.DataFrame:
    """Time-series of revenue/units for the given period frequency."""
    out = df.copy()
    out["period"] = out["date"].dt.to_period(freq).astype(str)
    res = out.groupby("period", as_index=False).agg(
        revenue=(REVENUE, "sum"), units=("units", "sum"), orders=("date", "count")
    )
    return res.sort_values("period")


def growth(df: pd.DataFrame, group: str | None = None) -> pd.DataFrame:
    """Period-over-period revenue growth (percent), optional by group.

    Returns a frame with ``period``, ``revenue`` and ``growth_pct``.
    """
    src = df.copy()
    if group:
        keys = ["period", group]
        res = src.groupby(keys, as_index=False)[REVENUE].sum()
        res["growth_pct"] = res.groupby(group)[REVENUE].pct_change() * 100
    else:
        res = src.assign(period=src["date"].dt.to_period("M").astype(str))
        res = res.groupby("period", as_index=False)[REVENUE].sum()
        res["growth_pct"] = res[REVENUE].pct_change() * 100
    return res


def top_products(df: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    """Top ``n`` products by revenue, with unit share."""
    agg = revenue_by(df, "product")
    total = float(agg[REVENUE].sum()) or 1.0
    agg["share_pct"] = (agg[REVENUE] / total * 100).round(2)
    return agg.head(n)


def monthly_ts(df: pd.DataFrame) -> pd.DataFrame:
    """Alias for :func:`trend` at month frequency (M)."""
    return trend(df, "M")


def build_reporter(period_agg: Callable[[pd.DataFrame], pd.DataFrame] = trend):
    """Return a closure bundling the standard metric set for one data slice.

    The returned callable takes a frame and returns a dict of DataFrames
    so dashboards/CLI can render a consistent report.
    """
    def report(df: pd.DataFrame) -> dict:
        return {
            "kpis": kpis(df),
            "trend": trend(df, "M"),
            "by_category": revenue_by(df, "category"),
            "by_region": revenue_by(df, "region"),
            "top_products": top_products(df, 10),
            "growth": growth(df),
        }
    return report
