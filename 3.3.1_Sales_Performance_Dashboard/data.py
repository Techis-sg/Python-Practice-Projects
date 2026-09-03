"""Sales data loading.

Loads normalized sales rows from one of three sources, in order of
preference:

1. A CSV file (``--csv``) — an explicit, portable dataset.
2. A PostgreSQL database via SQLAlchemy (``SALES_DB_URL`` env var).
3. A built-in deterministic sample generator (``SmallDataGain`` style),
   so the dashboard works out of the box with no credentials.

All sources return a frame with columns ``date``, ``category``,
``product``, ``region``, ``units``, ``unit_price``.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta

import pandas as pd

CATEGORIES = ["Electronics", "Apparel", "Home", "Sports", "Books"]
REGIONS = ["North", "South", "East", "West"]
PRODUCTS = {
    "Electronics": ["Laptop", "Monitor", "Keyboard", "Mouse", "Headset"],
    "Apparel": ["Shirt", "Jacket", "Jeans", "Shoes", "Cap"],
    "Home": ["Lamp", "Desk", "Chair", "Rug", "Blender"],
    "Sports": ["Water Bottle", "Yoga Mat", "Dumbbell", "Resistance Band"],
    "Books": ["Python Guide", "SQL Reference", "Data Science", "Algorithms"],
}
_PRICES = {
    "Laptop": 900, "Monitor": 200, "Keyboard": 60, "Mouse": 25, "Headset": 80,
    "Shirt": 30, "Jacket": 120, "Jeans": 55, "Shoes": 90, "Cap": 20,
    "Lamp": 45, "Desk": 180, "Chair": 150, "Rug": 110, "Blender": 70,
    "Water Bottle": 18, "Yoga Mat": 35, "Dumbbell": 40, "Resistance Band": 15,
    "Python Guide": 40, "SQL Reference": 45, "Data Science": 55, "Algorithms": 60,
}


def load_sales(csv_path: str | None = None, sample_days: int = 730) -> pd.DataFrame:
    """Load sales data.

    Args:
        csv_path: Optional path to a CSV file.
        sample_days: Days of history for the built-in sample.

    Returns:
        A normalized sales DataFrame. Raises ``ValueError`` if an
        explicitly requested source is gone/unavailable.
    """
    if csv_path:
        if not os.path.exists(csv_path):
            raise ValueError(f"CSV not found: {csv_path}")
        return normalize(pd.read_csv(csv_path))
    db_url = os.environ.get("SALES_DB_URL")
    if db_url:
        return load_postgres(db_url)
    return sample(sample_days)


def load_postgres(db_url: str) -> pd.DataFrame:
    """Load from PostgreSQL via SQLAlchemy (requires ``sqlalchemy``)."""
    from sqlalchemy import create_engine
    try:
        engine = create_engine(db_url)
        df = pd.read_sql_query("SELECT * FROM sales", engine)
        engine.dispose()
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"could not load from database: {exc}") from exc
    return normalize(df)


def sample(days: int = 730, seed: int = 42) -> pd.DataFrame:
    """Deterministic synthetic sales history (reproducible with ``seed``)."""
    rng = __import__("numpy").random.default_rng(seed)
    rows = []
    start = datetime(2024, 9, 1)
    for i in range(days):
        day = start + timedelta(days=i)
        for _region in REGIONS:
            for category, products in PRODUCTS.items():
                for product in products:
                    base = 3 if category == "Electronics" else 1
                    season = {"Q4": 1.3, "Q3": 1.1}.get(
                        _quarter(day), 1.0)
                    units = int(rng.poisson(base * season) +
                                (12 if _region == "West" else 0))
                    if units > 0:
                        rows.append({
                            "date": day, "category": category, "product": product,
                            "region": _region, "units": units,
                            "unit_price": _PRICES[product],
                        })
    return normalize(pd.DataFrame(rows))


def normalize(df: pd.DataFrame) -> pd.DataFrame:
    """Standardize column names and dtypes for the metric layer."""
    out = df.copy()
    out["date"] = pd.to_datetime(out["date"])
    for col in ("category", "product", "region"):
        if col in out.columns:
            out[col] = out[col].astype(str)
    return out


def _quarter(day: datetime) -> str:
    return f"Q{(day.month - 1) // 3 + 1}"
