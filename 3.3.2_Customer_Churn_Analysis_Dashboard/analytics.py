"""Churn analytics over a scored customer DataFrame.

Expects a frame with a ``churned`` label and model ``churn_prob`` /
``at_risk`` columns (see :mod:`model`). Computes:

* overall and by-segment churn rates,
* the at-risk customer list,
* risk-severity distribution,
* summary metrics (text / JSON / CSV ready).
"""

from __future__ import annotations

import pandas as pd

from model import RISK_THRESHOLD


def summary(df: pd.DataFrame) -> dict:
    """Headline churn metrics."""
    total = int(len(df))
    if total == 0:
        return {"customers": 0, "churned": 0, "churn_rate": 0.0,
                "at_risk": 0, "at_risk_pct": 0.0, "avg_prob": 0.0}
    churned = int(df["churned"].sum())
    at_risk = int(df["at_risk"].sum())
    return {
        "customers": total,
        "churned": churned,
        "churn_rate": round(churned / total * 100, 2),
        "at_risk": at_risk,
        "at_risk_pct": round(at_risk / total * 100, 2),
        "avg_prob": round(float(df["churn_prob"].mean()), 4),
    }


def at_risk_list(df: pd.DataFrame, limit: int = 50) -> pd.DataFrame:
    """Top at-risk customers by churn probability."""
    flagged = df[df["at_risk"]].sort_values("churn_prob", ascending=False)
    cols = [c for c in ["customer_id", "churn_prob", "tenure_months",
                        "contract_type", "support_tickets", "usage_hours",
                        "reason"] if c in flagged.columns]
    return flagged[cols].head(limit)


def by(df: pd.DataFrame, group: str) -> pd.DataFrame:
    """Churn rate and customer count grouped by ``group``."""
    g = df.groupby(group)
    res = g.size().rename("customers").reset_index()
    res["churned"] = g["churned"].sum().reset_index(drop=True)
    res["churn_rate"] = (res["churned"] / res["customers"] * 100).round(2)
    return res.sort_values("churn_rate", ascending=False)


def risk_bands(df: pd.DataFrame) -> pd.DataFrame:
    """Count of customers in probability bands."""
    bands = ["0-0.25", "0.25-0.5", "0.5-0.75", "0.75-1.0"]
    labels = pd.cut(df["churn_prob"], bins=[0, 0.25, 0.5, 0.75, 1.01],
                    labels=bands, include_lowest=True)
    return labels.value_counts().reindex(bands, fill_value=0).rename_axis(
        "band").reset_index(name="count")


def sample_flagged(df: pd.DataFrame, n: int = 8) -> list[dict]:
    """Small JSON-friendly sample of at-risk rows for reports."""
    flagged = at_risk_list(df, limit=n)
    return flagged.to_dict(orient="records")
