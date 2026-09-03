"""Marketing Campaign ROI Tracker — Streamlit interactive UI.

Run with:

    streamlit run app.py

Loads campaign data (CSV / DB / sample), and renders ROI KPIs, channel /
campaign breakdowns, and spend-vs-revenue trends. Computation lives in
``metrics.py`` so it stays testable.
"""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from data import load_campaigns
from metrics import by_group, kpis, trend


@st.cache_data
def load_data(csv_path: str | None, days: int) -> pd.DataFrame:
    return load_campaigns(csv_path=csv_path, days=days)


def render() -> None:
    st.set_page_config(page_title="Marketing Campaign ROI Tracker",
                       layout="wide")
    st.title("Marketing Campaign ROI Tracker")

    with st.sidebar:
        st.header("Data")
        csv_path = st.text_input("CSV path (optional)", value="")
        days = st.slider("Sample days", 30, 365, 180)
        df = load_data(csv_path or None, days)

        st.header("Filters")
        channels = st.multiselect("Channels", sorted(df["channel"].unique()),
                                  default=sorted(df["channel"].unique()))
        min_roi, max_roi = st.slider("ROI % range", -100.0, 500.0, (-100.0, 500.0))

    sel = df[df["channel"].isin(channels)]
    if sel.empty:
        st.warning("No data for the selected filters.")
        return

    grouped = by_group(sel, "campaign")
    sel_campaigns = grouped[
        (grouped["roi_pct"] >= min_roi) & (grouped["roi_pct"] <= max_roi)
    ]["campaign"].tolist()
    sel = sel[sel["campaign"].isin(sel_campaigns)]
    if sel.empty:
        st.warning("No campaigns match the ROI filter.")
        return

    k = kpis(sel)
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Spend", f"${k['spend']:,}")
    c2.metric("Revenue", f"${k['revenue']:,}")
    c3.metric("ROAS", f"{k['roas']}x")
    c4.metric("ROI", f"{k['roi_pct']}%")
    c5.metric("CPA", f"${k['cpa']}")

    r1, r2 = st.columns(2)
    by_c = by_group(sel, "channel")
    r1.plotly_chart(px.bar(by_c, x="channel", y="roi_pct",
                           title="ROI % by Channel"), use_container_width=True)
    by_cmp = by_group(sel, "campaign")
    r2.plotly_chart(px.bar(by_cmp, x="campaign", y="roas",
                           title="ROAS by Campaign"), use_container_width=True)

    tr = trend(sel, "M")
    st.plotly_chart(px.line(tr, x="period", y=["spend", "revenue"],
                            markers=True, title="Spend vs Revenue Trend"),
                    use_container_width=True)


if __name__ == "__main__":
    render()
