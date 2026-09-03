"""Marketing campaign data loading and ads-API seam.

Loads normalized campaign performance rows from one of these sources:

1. A CSV file (``--csv``).
2. A PostgreSQL database via SQLAlchemy (``CAMPAIGNS_DB_URL`` env var).
3. A built-in deterministic sample generator (no credentials needed).

For the "live" integrations in the spec (Google Ads / Meta Ads), a
:class:`AdsApiFetcher` seam is provided that, in dry-run mode, records and
returns a representative payload without making any network call or
requiring API credentials — so the pipeline is testable offline while
still exposing a clear integration point for real API keys.
"""

from __future__ import annotations

import hashlib
import os
from datetime import datetime, timedelta

import pandas as pd

CHANNELS = ["Social", "Search", "Display", "Email", "Video"]
CAMPAIGNS = {
    "Social": ["fb_launch", "ig_retarget", "ig_brand"],
    "Search": ["g_alpha", "g_beta", "g_brand"],
    "Display": ["d_promos", "d_remarket"],
    "Email": ["m_news", "m_winback"],
    "Video": ["yt_announce", "yt_tutorial"],
}
_BASE = ["campaign", "channel", "date", "impressions", "clicks",
         "conversions", "spend", "attributed_revenue"]


def load_campaigns(csv_path: str | None = None, days: int = 180) -> pd.DataFrame:
    """Load normalized campaign rows.

    Args:
        csv_path: Optional path to a CSV file.
        days: History length for the built-in sample.

    Returns:
        A normalized DataFrame. Raises ``ValueError`` if an explicitly
        requested CSV is missing or malformed.
    """
    if csv_path:
        if not os.path.exists(csv_path):
            raise ValueError(f"CSV not found: {csv_path}")
        return normalize(pd.read_csv(csv_path))
    db_url = os.environ.get("CAMPAIGNS_DB_URL")
    if db_url:
        return load_postgres(db_url)
    return sample(days)


def load_postgres(db_url: str) -> pd.DataFrame:
    """Load campaign rows from PostgreSQL via SQLAlchemy."""
    from sqlalchemy import create_engine
    try:
        engine = create_engine(db_url)
        df = pd.read_sql_query("SELECT * FROM campaigns", engine)
        engine.dispose()
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"could not load from database: {exc}") from exc
    return normalize(df)


def sample(days: int = 180, seed: int = 11) -> pd.DataFrame:
    """Deterministic synthetic campaign history (reproducible with ``seed``)."""
    import numpy as np
    rng = np.random.default_rng(seed)
    rows = []
    start = datetime(2026, 1, 1)
    base_impressions = {
        "Social": 8000, "Search": 5000, "Display": 12000,
        "Email": 2000, "Video": 7000,
    }
    for ch, campaigns in CAMPAIGNS.items():
        for campaign in campaigns:
            ctr_base = {"Search": 0.04, "Email": 0.06,
                        "Social": 0.02, "Display": 0.004, "Video": 0.01}[ch]
            cvr = {"Search": 0.05, "Email": 0.08, "Display": 0.008,
                   "Social": 0.03, "Video": 0.02}[ch]
            cpa = {"Search": 8, "Email": 4, "Display": 15,
                   "Social": 9, "Video": 12}[ch]
            for i in range(days):
                day = start + timedelta(days=i)
                imp = int(rng.poisson(base_impressions[ch] * (1 + 0.002 * i)))
                clicks = int(imp * ctr_base * float(rng.uniform(0.7, 1.3)))
                conv = int(clicks * cvr * float(rng.uniform(0.7, 1.3)))
                spend = round(float(conv * cpa * rng.uniform(0.8, 1.2)), 2)
                acv = round(float(conv) * float(rng.uniform(30, 90)), 2)
                rows.append({
                    "campaign": campaign, "channel": ch, "date": day,
                    "impressions": imp, "clicks": clicks,
                    "conversions": conv, "spend": spend,
                    "attributed_revenue": acv,
                })
    return normalize(pd.DataFrame(rows))


def normalize(df: pd.DataFrame) -> pd.DataFrame:
    """Standardize column names and numeric dtypes."""
    out = df.copy()
    if "channel" not in out.columns and "campaign" in out.columns:
        out["channel"] = "other"
    out["date"] = pd.to_datetime(out["date"])
    for col in ["impressions", "clicks", "conversions"]:
        out[col] = pd.to_numeric(out[col], errors="coerce").fillna(0).astype(int)
    for col in ["spend", "attributed_revenue"]:
        out[col] = pd.to_numeric(out[col], errors="coerce").fillna(0.0)
    for col in ("campaign", "channel"):
        if col in out.columns:
            out[col] = out[col].astype(str).str.strip()
    return out


class AdsApiFetcher:
    """Dry-run seam for a Google/Meta Ads API.

    ``fetch()`` returns a deterministic pseudo-payload derived from the
    source name — no network call, no credentials required. A real
    integration would replace the body of ``fetch()`` with an
    authenticated API call (e.g. Google Ads ``metrics`` or Meta Ads
    ``insights``).
    """

    def fetch(self, source: str = "ads", days: int = 90) -> pd.DataFrame:
        digest = hashlib.sha256(source.encode("utf-8")).hexdigest()
        seed = int(digest[:8], 16) % (2**32)
        df = sample(days, seed=seed)
        df["source"] = source
        return df
