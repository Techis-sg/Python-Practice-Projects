"""Sales Performance Dashboard — Streamlit interactive UI.

Run with:

    streamlit run app.py

Loads sales data (CSV / DB / built-in sample), lets the user filter by
date range, category and region, and renders KPI cards plus Plotly
charts. All computation lives in :mod:`metrics` so it stays testable.
"""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from data import load_sales
from metrics import add_revenue, kpis, revenue_by, top_products, trend, growth


@st.cache_data
def load_data(csv_path: str | None, days: int) -> pd.DataFrame:
    return add_revenue(load_sales(csv_path=csv_path, sample_days=days))


def render() -> None:
    st.set_page_config(page_title="Sales Performance Dashboard",
                       layout="wide")
    st.title("Sales Performance Dashboard")

    with st.sidebar:
        st.header("Data")
        csv_path = st.text_input("CSV path (optional)", value="")
        days = st.slider("Sample days", 90, 1095, 730)
        df = load_data(csv_path or None, days)

        st.header("Filters")
        cats = st.multiselect("Categories", sorted(df["category"].unique()),
                              default=sorted(df["category"].unique()))
        regs = st.multiselect("Regions", sorted(df["region"].unique()),
                              default=sorted(df["region"].unique()))
        min_d, max_d = df["date"].min().to_pydatetime(), df["date"].max().to_pydatetime()
        start, end = st.date_input("Date range",
                                   value=(min_d, max_d), min_value=min_d,
                                   max_value=max_d)

    sel = df[(df["category"].isin(cats)) & (df["region"].isin(regs))]
    if len(start) == 1 and not isinstance(start, tuple):
        pass
    if isinstance(start, tuple):
        sel = sel[(sel["date"] >= pd.Timestamp(start[0]))
                  & (sel["date"] <= pd.Timestamp(end))]
    else:
        sel = sel[sel["date"] >= pd.Timestamp(start)]

    if sel.empty:
        st.warning("No data for the selected filters.")
        return

    k = kpis(sel)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Revenue", f"${k['revenue']:,}")
    c2.metric("Units", f"{k['units']:,}")
    c3.metric("Orders", f"{k['orders']:,}")
    c4.metric("Avg Order Value", f"${k['avg_order_value']:,}")

    r1, r2 = st.columns(2)
    r1.plotly_chart(px.line(trend(sel), x="period", y="revenue",
                            markers=True, title="Revenue Trend"),
                    use_container_width=True)
    r2.plotly_chart(px.bar(revenue_by(sel, "category"), x="category",
                           y="revenue", title="Revenue by Category"),
                    use_container_width=True)

    r3, r4 = st.columns(2)
    r3.plotly_chart(px.bar(revenue_by(sel, "region"), x="region",
                           y="revenue", title="Revenue by Region"),
                    use_container_width=True)
    r4.plotly_chart(px.bar(top_products(sel, 8), x="product",
                           y="revenue", title="Top Products"),
                    use_container_width=True)

    g = growth(sel)
    st.plotly_chart(px.bar(g, x="period", y="growth_pct",
                           title="Month-over-Month Revenue Growth (%)"),
                    use_container_width=True)


if __name__ == "__main__":
    render()
