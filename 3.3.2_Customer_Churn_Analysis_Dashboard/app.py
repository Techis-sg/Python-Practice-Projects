"""Customer Churn Analysis Dashboard — Streamlit interactive UI.

Run with:

    streamlit run app.py

Loads customer data (CSV / DB / built-in sample), scores each customer
with the selected model, and renders summary KPIs, at-risk customers, and
churn breakdown charts. Computation lives in ``model.py``/``analytics.py``
so it stays testable.
"""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from analytics import at_risk_list, by, risk_bands, summary
from data import load_customers
from model import RuleScorer, SklearnModel, score_column


@st.cache_data
def load_data(csv_path: str | None, n: int) -> pd.DataFrame:
    return load_customers(csv_path=csv_path, sample_n=n)


@st.cache_data
def score(df: pd.DataFrame, use_sklearn: bool) -> pd.DataFrame:
    if use_sklearn:
        return score_column(df, SklearnModel().fit(df))
    return score_column(df, RuleScorer())


def render() -> None:
    st.set_page_config(page_title="Customer Churn Analysis",
                       layout="wide")
    st.title("Customer Churn Analysis Dashboard")

    with st.sidebar:
        st.header("Data")
        csv_path = st.text_input("CSV path (optional)", value="")
        n = st.slider("Sample customers", 500, 5000, 2000)
        use_sklearn = st.checkbox("Use scikit-learn model",
                                  value=False)
        df = load_data(csv_path or None, n)
        scored = score(df, use_sklearn)

        st.header("Filters")
        min_prob, max_prob = st.slider("Probability range", 0.0, 1.0,
                                       (0.0, 1.0))
        contracts = st.multiselect("Contracts", sorted(scored["contract_type"].unique()),
                                   default=sorted(scored["contract_type"].unique()))

    sel = scored[(scored["churn_prob"] >= min_prob)
                 & (scored["churn_prob"] <= max_prob)
                 & (scored["contract_type"].isin(contracts))]

    if sel.empty:
        st.warning("No customers for the selected filters.")
        return

    s = summary(sel)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Customers", f"{s['customers']:,}")
    c2.metric("Churn rate", f"{s['churn_rate']}%")
    c3.metric("At risk", f"{s['at_risk']:,} ({s['at_risk_pct']}%)")
    c4.metric("Avg probability", f"{s['avg_prob']}")

    st.subheader("Top at-risk customers")
    st.dataframe(at_risk_list(sel, 20))

    r1, r2 = st.columns(2)
    by_c = by(sel, "contract_type")
    r1.plotly_chart(px.bar(by_c, x="contract_type", y="churn_rate",
                           title="Churn by Contract"), use_container_width=True)
    by_p = by(sel, "payment_method")
    r2.plotly_chart(px.bar(by_p, x="payment_method", y="churn_rate",
                           title="Churn by Payment Method"), use_container_width=True)

    r3, r4 = st.columns(2)
    bands = risk_bands(sel)
    r3.plotly_chart(px.bar(bands, x="band", y="count",
                           title="Risk Distribution"), use_container_width=True)
    r4.plotly_chart(
        px.histogram(sel, x="tenure_months",
                     color=sel["churned"].map({0: "active", 1: "churned"}),
                     barmode="overlay",
                     title="Tenure vs Churn"),
        use_container_width=True)


if __name__ == "__main__":
    render()
