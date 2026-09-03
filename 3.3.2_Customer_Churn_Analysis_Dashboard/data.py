"""Customer data loading for the Churn Analysis Dashboard.

Loads normalized customer records from one of three sources, in order of
preference:

1. A CSV file (``--csv``).
2. A PostgreSQL database via SQLAlchemy (``CUSTOMERS_DB_URL`` env var).
3. A built-in deterministic sample generator, so the dashboard works out
   of the box with no credentials.

Expected columns (all optional except ``customer_id``): ``tenure_months``,
``monthly_charges``, ``contract_type``, ``payment_method``,
``support_tickets``, ``usage_hours``, ``has_partner``,
``has_dependents``, ``churned`` (0/1 target). Missing optional columns
are defaulted.
"""

from __future__ import annotations

import os
from datetime import datetime

import pandas as pd

CONTRACTS = ["month-to-month", "one_year", "two_year"]
PAYMENTS = ["electronic", "mailed_check", "bank_transfer", "credit_card"]
BASE_COLS = ["customer_id", "tenure_months", "monthly_charges", "contract_type",
             "payment_method", "support_tickets", "usage_hours", "has_partner",
             "has_dependents", "churned"]


def load_customers(csv_path: str | None = None, sample_n: int = 2000) -> pd.DataFrame:
    """Load normalized customer records.

    Args:
        csv_path: Optional path to a CSV file.
        sample_n: Number of customers for the built-in sample.

    Returns:
        A normalized DataFrame. Raises ``ValueError`` if an explicitly
        requested CSV is missing.
    """
    if csv_path:
        if not os.path.exists(csv_path):
            raise ValueError(f"CSV not found: {csv_path}")
        return normalize(pd.read_csv(csv_path))
    db_url = os.environ.get("CUSTOMERS_DB_URL")
    if db_url:
        return load_postgres(db_url)
    return sample(sample_n)


def load_postgres(db_url: str) -> pd.DataFrame:
    """Load customer rows from PostgreSQL via SQLAlchemy."""
    from sqlalchemy import create_engine
    try:
        engine = create_engine(db_url)
        df = pd.read_sql_query("SELECT * FROM customers", engine)
        engine.dispose()
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"could not load from database: {exc}") from exc
    return normalize(df)


def sample(n: int = 2000, seed: int = 7) -> pd.DataFrame:
    """Deterministic synthetic customer history (reproducible with ``seed``)."""
    rng = __import__("numpy").random.default_rng(seed)
    rows = []
    now = datetime(2026, 1, 1)
    for i in range(n):
        contract = rng.choice(CONTRACTS, p=[0.5, 0.3, 0.2])
        payment = rng.choice(PAYMENTS, p=[0.35, 0.25, 0.2, 0.2])
        tenure = int(rng.integers(1, 72 + 1))
        base = {"month-to-month": 1.6, "one_year": 1.0, "two_year": 0.8}[contract]
        charges = round(float(rng.uniform(20, 120)) * base, 2)
        tickets = int(rng.poisson(0.4 if contract != "month-to-month" else 1.2))
        usage = float(rng.uniform(2, 60))
        partner = bool(rng.integers(0, 2))
        dependents = bool(rng.integers(0, 2))

        # Churn risk grows with short tenure, month-to-month contract,
        # high support tickets, and low usage.
        score = 0.0
        if contract == "month-to-month":
            score += 0.55
        if tenure < 12:
            score += 0.25
        score += min(0.3, 0.06 * tickets)
        if not partner:
            score += 0.1
        if usage < 10:
            score += 0.15
        churned = int(rng.random() < score)

        rows.append({
            "customer_id": f"C{i+1:05d}",
            "tenure_months": tenure,
            "monthly_charges": charges,
            "contract_type": contract,
            "payment_method": payment,
            "support_tickets": tickets,
            "usage_hours": round(usage, 2),
            "has_partner": partner,
            "has_dependents": dependents,
            "churned": churned,
        })
    return normalize(pd.DataFrame(rows))


def normalize(df: pd.DataFrame) -> pd.DataFrame:
    """Standardize column names/dtypes and fill missing optional columns."""
    out = df.copy()
    for col in BASE_COLS:
        if col not in out.columns:
            out[col] = {
                "tenure_months": 0, "monthly_charges": 0.0,
                "contract_type": "month-to-month", "payment_method": "electronic",
                "support_tickets": 0, "usage_hours": 0.0, "has_partner": False,
                "has_dependents": False, "churned": 0,
            }.get(col, "")
    out["tenure_months"] = pd.to_numeric(out["tenure_months"], errors="coerce").fillna(0).astype(int)
    out["monthly_charges"] = pd.to_numeric(out["monthly_charges"], errors="coerce").fillna(0.0)
    out["support_tickets"] = pd.to_numeric(out["support_tickets"], errors="coerce").fillna(0).astype(int)
    out["usage_hours"] = pd.to_numeric(out["usage_hours"], errors="coerce").fillna(0.0)
    out["churned"] = pd.to_numeric(out["churned"], errors="coerce").fillna(0).astype(int)
    for col in ("has_partner", "has_dependents"):
        out[col] = out[col].astype(bool)
    for col in ("contract_type", "payment_method"):
        out[col] = out[col].astype(str).str.strip().str.lower()
    return out
