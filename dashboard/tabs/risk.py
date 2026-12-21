"""Risk tab: rolling return and volatility, risk contribution by category, fund correlations."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard import glossary as g
from dashboard.context import Context
from dashboard.scenarios import CAT_OF, U
from dashboard.style import GRID, NEUTRAL, SMOOTHED_FUNDS_NOTE, show, style_fig
from portfolio.engine import risk_contributions
from portfolio.metrics import rolling_return, rolling_volatility


def risk_by_category(ctx: Context, name: str) -> tuple[pd.Series, pd.Series]:
    """(share of capital, share of risk) per category for one portfolio over the analysis window."""
    w = ctx.weights_of(name)
    rc = risk_contributions(ctx.window, w)
    cap_cat = w.groupby(CAT_OF).sum().reindex(U.categories).fillna(0)
    risk_cat = rc.groupby(CAT_OF.reindex(rc.index)).sum().reindex(U.categories).fillna(0)
    return cap_cat, risk_cat


def render(ctx: Context) -> None:
    win = st.radio("Rolling window", [12, 24, 36], horizontal=True, format_func=lambda m: f"{m} months",
                   help=g.ROLLING_WINDOW)
    if ctx.n_months <= win:
        st.info(f"The selected period has {ctx.n_months} months. Pick a longer period or a shorter window "
                "to see rolling statistics.")
    else:
        c1, c2 = st.columns(2)
        fig = go.Figure()
        for name, r in ctx.series.items():
            rr = rolling_return(r, win).dropna()
            fig.add_scatter(x=rr.index, y=rr.values, name=name, mode="lines", line=ctx.line_style(name),
                            hovertemplate="%{y:.1%}")
        fig.update_layout(title=f"Rolling {win}-month return{' (annualized)' if win > 12 else ''}")
        with c1:
            show(style_fig(fig, height=340))
        fig = go.Figure()
        for name, r in ctx.series.items():
            rv = rolling_volatility(r, win).dropna()
            fig.add_scatter(x=rv.index, y=rv.values, name=name, mode="lines", line=ctx.line_style(name),
                            hovertemplate="%{y:.1%}")
        fig.update_layout(title=f"Rolling {win}-month volatility (annualized)")
        with c2:
            show(style_fig(fig, height=340))

    st.markdown("**Where does the risk come from?**", help=g.RISK_SHARE)
    st.caption("Share of capital in each category vs its share of total portfolio risk (variance), estimated from "
               "the covariance of monthly fund returns over the selected period. A category whose risk share is far "
               "above its capital share is driving most of the ups and downs.")
    port_names = ctx.port_names
    per_row = 3 if len(port_names) > 4 else min(len(port_names), 2)
    rc_cols = [c for _ in range(-(-len(port_names) // per_row)) for c in st.columns(per_row)]
    for col, name in zip(rc_cols, port_names):
        cap_cat, risk_cat = risk_by_category(ctx, name)
        fig = go.Figure()
        fig.add_bar(y=U.categories, x=cap_cat.values, name="Share of capital", orientation="h",
                    marker_color=NEUTRAL, hovertemplate="%{x:.1%}")
        fig.add_bar(y=U.categories, x=risk_cat.values, name="Share of risk", orientation="h",
                    marker_color=ctx.color_of(name), hovertemplate="%{x:.1%}")
        fig.update_layout(title=name, barmode="group", bargap=0.3)
        style_fig(fig, height=280, hover="y unified")
        fig.update_xaxes(tickformat=".0%", gridcolor=GRID)
        fig.update_yaxes(autorange="reversed", gridcolor="rgba(0,0,0,0)")
        with col:
            show(fig)

    st.markdown("**Correlation of monthly returns**", help=g.CORRELATION)
    corr_df = ctx.window.rename(columns=U.label).join(ctx.bm.rename(ctx.bm_name))
    corr = corr_df.corr()
    fig = go.Figure(go.Heatmap(
        z=corr.values, x=corr.columns, y=corr.index, zmin=-1, zmax=1,
        colorscale=[[0, "#e34948"], [0.5, "#f0efec"], [1, "#2a78d6"]],
        text=corr.round(2).values, texttemplate="%{text}", textfont=dict(size=10),
        hovertemplate="%{y} × %{x}: %{z:.2f}<extra></extra>",
    ))
    fig.update_layout(height=520, margin=dict(l=8, r=8, t=8, b=8))
    fig.update_yaxes(autorange="reversed")
    show(fig)
    st.info("ℹ️ " + SMOOTHED_FUNDS_NOTE)
