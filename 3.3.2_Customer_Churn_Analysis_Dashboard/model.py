"""Churn scoring for the Customer Churn Analysis Dashboard.

Two interchangeable scorers behind one interface:

* :class:`RuleScorer` — a deterministic, dependency-light heuristic that
  turns tenure, contract, support tickets, usage and demographics into a
  0..1 churn probability (plus an at-risk flag). Fully offline.
* :class:`SklearnModel` — wraps an optional scikit-learn classifier
  (LogisticRegression by default) trained on the encoded features, when
  ``scikit-learn`` is installed.

Both return a ``Score`` with ``probability``, ``at_risk``, and a
human-readable ``reason`` so the dashboard can explain *why* a customer is
flagged.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from features import encode_matrix

RISK_THRESHOLD = 0.5


@dataclass
class Score:
    """Churn score for one customer.

    Attributes:
        probability: Model churn probability in 0..1.
        at_risk: True when probability >= :data:`RISK_THRESHOLD`.
        reason: Short human-readable justification.
    """

    probability: float
    at_risk: bool
    reason: str


def score_column(df: pd.DataFrame, scorer) -> pd.DataFrame:
    """Return a copy of ``df`` with a ``churn_prob`` and ``at_risk`` column."""
    out = df.copy()
    probs = []
    risks = []
    reasons = []
    for row in out.itertuples(index=False):
        s = scorer(row._asdict())
        probs.append(round(s.probability, 4))
        risks.append(s.at_risk)
        reasons.append(s.reason)
    out["churn_prob"] = probs
    out["at_risk"] = risks
    out["reason"] = reasons
    return out


class RuleScorer:
    """Deterministic heuristic churn scorer (no external dependency)."""

    def __call__(self, row: dict) -> Score:
        tenure = float(row.get("tenure_months", 0))
        contract = str(row.get("contract_type", "")).lower()
        tickets = float(row.get("support_tickets", 0))
        usage = float(row.get("usage_hours", 0))
        partner = bool(row.get("has_partner", False))
        p = 0.15
        reasons = []

        if contract == "month-to-month":
            p += 0.35
            reasons.append("month-to-month")
        elif contract == "one_year":
            p += 0.10
        if tenure < 6:
            p += 0.25
            reasons.append("tenure<6mo")
        elif tenure < 12:
            p += 0.12
            reasons.append("tenure<12mo")
        if tickets >= 4:
            p += 0.25
            reasons.append("many tickets")
        elif tickets >= 2:
            p += 0.12
        if usage < 8:
            p += 0.20
            reasons.append("low usage")
        if not partner:
            p += 0.10
            reasons.append("no partner")

        p = min(0.98, p)
        at_risk = p >= RISK_THRESHOLD
        reason = "; ".join(reasons) if reasons else "low risk profile"
        return Score(probability=p, at_risk=at_risk, reason=reason)


class SklearnModel:
    """Optional scikit-learn classifier wrapper.

    Args:
        model: An sklearn estimator (defaults to a LogisticRegression
            fitted on demand). Requires ``scikit-learn`` to be installed.
    """

    def __init__(self, model=None) -> None:
        self.model = model
        self._fitted = False

    def fit(self, df: pd.DataFrame, target: str = "churned") -> "SklearnModel":
        from sklearn.linear_model import LogisticRegression
        X = encode_matrix(df)
        y = df[target].astype(int)
        self.model = self.model or LogisticRegression(max_iter=1000)
        self.model.fit(X, y)
        self._fitted = True
        return self

    def __call__(self, row: dict) -> Score:
        if not self._fitted:
            raise ValueError("SklearnModel must be fit before scoring")
        frame = pd.DataFrame([row])
        X = encode_matrix(frame)
        prob = float(self.model.predict_proba(X)[0][1])
        at_risk = prob >= RISK_THRESHOLD
        reason = "sklearn model" if at_risk else "below risk threshold"
        return Score(probability=prob, at_risk=at_risk, reason=reason)
