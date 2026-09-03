"""Marketing Campaign ROI Tracker — Dash interactive UI (alternative to
the Streamlit ``app.py``, matching the spec's Dash stack).

Run with:

    python dash_app.py

Requires ``dash`` + ``plotly``. Renders ROI KPIs, channel/campaign
breakdowns, and a spend-vs-revenue trend with a channel filter, all
computed from :mod:`metrics`.
"""

from __future__ import annotations

import dash
from dash import Input, Output, dcc, html
import plotly.express as px

from data import load_campaigns
from metrics import by_group, kpis, trend


def build_app(days: int = 180) -> dash.Dash:
    df = load_campaigns(days=days)
    channels = sorted(df["channel"].unique())
    app = dash.Dash(__name__)
    app.title = "Marketing Campaign ROI Tracker"

    app.layout = html.Div([
        html.H1("Marketing Campaign ROI Tracker"),
        html.Label("Channels"),
        dcc.Dropdown(id="channel", options=[{"label": c, "value": c}
                                            for c in channels],
                     value=channels, multi=True),
        html.Div(id="kpis", style={"marginTop": "12px"}),
        dcc.Graph(id="roi"),
        dcc.Graph(id="trend"),
        dcc.Graph(id="campaign"),
    ])

    @app.callback(Output("kpis", "children"), Output("roi", "figure"),
                  Output("trend", "figure"), Output("campaign", "figure"),
                  Input("channel", "value"))
    def update(chosen):
        chosen = chosen or channels
        sel = df[df["channel"].isin(chosen)]
        k = kpis(sel)
        kpis_html = html.Div([
            html.Span(f"Spend ${k['spend']:,}  "),
            html.Span(f"Revenue ${k['revenue']:,}  "),
            html.Span(f"ROAS {k['roas']}x  ROI {k['roi_pct']}%  "
                      f"CPA ${k['cpa']}  {k['conversions']:,} conversions"),
        ])
        by_c = by_group(sel, "channel")
        roi_fig = px.bar(by_c, x="channel", y="roi_pct",
                         title="ROI % by Channel")
        tr = trend(sel, "M")
        trend_fig = px.line(tr, x="period", y=["spend", "revenue"],
                            markers=True, title="Spend vs Revenue")
        by_cmp = by_group(sel, "campaign")
        cmp_fig = px.bar(by_cmp, x="campaign", y="roas",
                         title="ROAS by Campaign")
        cmp_fig.update_xaxes(tickangle=-40)
        return kpis_html, roi_fig, trend_fig, cmp_fig

    return app


if __name__ == "__main__":
    build_app().run(debug=False)
