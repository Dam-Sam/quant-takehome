"""Allocation & funds tab: category allocation, fund universe table, weight drift between rebalances."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard import glossary as g
from dashboard.context import Context
from dashboard.scenarios import CAT_OF, U
from dashboard.style import CATEGORY_COLORS, pct, show, style_fig
from portfolio.metrics import compute_metrics


def category_weights(ctx: Context) -> pd.DataFrame:
    """Target weight of each category (rows) per portfolio (columns), as fractions."""
    return pd.DataFrame({name: ctx.weights_of(name).groupby(CAT_OF).sum().reindex(U.categories).fillna(0)
                         for name in ctx.port_names})


def drift_by_category(ctx: Context, name: str) -> pd.DataFrame:
    """Beginning-of-month category weights (columns) of one portfolio as they drift between rebalances."""
    sim = ctx.sims[name].drop(columns="return")
    return sim.T.groupby(CAT_OF.reindex(sim.columns)).sum().T.reindex(columns=U.categories).fillna(0)


def render(ctx: Context) -> None:
    port_names = ctx.port_names
    cat_tbl = category_weights(ctx)
    st.markdown("**Target allocation by category**", help=g.TARGET_ALLOCATION)
    fig = go.Figure()
    for name in port_names:
        fig.add_bar(x=cat_tbl.index, y=cat_tbl[name], name=name, marker_color=ctx.color_of(name),
                    text=[pct(v, 0) for v in cat_tbl[name]], textposition="outside",
                    hovertemplate="%{y:.1%}")
    fig.update_layout(barmode="group", bargap=0.3)
    show(style_fig(fig, height=320))

    fund_metrics = {f: compute_metrics(ctx.window[f], ctx.rf) for f in ctx.window.columns}
    asset_type = U.mapping.set_index("fund")["asset_type"]
    rows = []
    for f in U.mapping["fund"]:
        m = fund_metrics[f]
        row = {"Fund": f, "Category": CAT_OF[f], "Asset type": asset_type[f]}
        for name in port_names:
            row[f"Weight · {name}"] = pct(ctx.weights_of(name).get(f, 0.0), 1)
        row.update({
            "Ann. return": pct(m["Annualized Return"]),
            "Volatility": pct(m["Annualized Volatility"]),
            "Sharpe": f"{m['Sharpe Ratio']:.2f}",
            "Max drawdown": pct(m["Max Drawdown"]),
        })
        rows.append(row)
    st.markdown("**Fund universe: target weights and stand-alone performance over the selected period**",
                help=g.FUND_TABLE)
    help_of = {**g.FUND_COLUMNS, **{f"Weight · {n}": g.FUND_COLUMNS["Weight"] for n in port_names}}
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True,
                 column_config={c: st.column_config.Column(help=h) for c, h in help_of.items()})

    if ctx.rebalance != "M":
        st.markdown("**How weights drifted between rebalances**", help=g.DRIFT)
        drift_name = st.selectbox("Scenario", port_names, key="drift_sel")
        by_cat = drift_by_category(ctx, drift_name)
        fig = go.Figure()
        for i, c in enumerate(U.categories):
            fig.add_scatter(x=by_cat.index, y=by_cat[c], name=c, mode="lines",
                            line=dict(width=2, color=CATEGORY_COLORS[i % len(CATEGORY_COLORS)]), hovertemplate="%{y:.1%}")
        fig.update_layout(title="Beginning-of-month category weights")
        show(style_fig(fig, height=320))
    else:
        st.caption("With monthly rebalancing the weights are reset to target every month, so they do not drift. "
                   "Pick another rebalancing frequency in the sidebar to see drift.")
