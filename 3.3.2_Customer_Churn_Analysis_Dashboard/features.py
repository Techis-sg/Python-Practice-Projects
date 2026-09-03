"""Feature encoding for the churn model.

Converts the normalized customer DataFrame into a numeric matrix suitable
for scikit-learn: ordinal/one-hot encoding for contract and payment method,
boolean demos as 0/1, and scaled numeric features. No untrusted string is
ever interpreted — categories map through fixed vocabularies (see
``SECURITY.md``).
"""

from __future__ import annotations

import pandas as pd

CONTRACT_ORDER = ["month-to-month", "one_year", "two_year"]
BINARY_COLS = ["has_partner", "has_dependents"]
NUMERIC_COLS = ["tenure_months", "monthly_charges", "support_tickets",
                "usage_hours"]


def encode_matrix(df: pd.DataFrame) -> pd.DataFrame:
    """Return a numeric feature matrix for :mod:`model`.

    Args:
        df: Normalized customer frame (see :mod:`data`).

    Returns:
        A DataFrame of numeric features with a stable column order.
    """
    out = pd.DataFrame(index=df.index)

    contract = df["contract_type"].astype(str).str.strip()
    for name in CONTRACT_ORDER:
        out[f"contract_{name}"] = (contract == name).astype(int)
    out["contract_index"] = contract.map(
        {n: i for i, n in enumerate(CONTRACT_ORDER)}).fillna(len(CONTRACT_ORDER))

    out["electronic_payment"] = (
        df["payment_method"].astype(str).str.strip() == "electronic").astype(int)

    for col in BINARY_COLS:
        out[col] = df[col].astype(bool).astype(int)

    for col in NUMERIC_COLS:
        out[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)

    return out
