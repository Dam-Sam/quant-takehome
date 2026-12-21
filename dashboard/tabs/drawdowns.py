"""Drawdowns & recovery tab: underwater chart and the list of declines."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard import glossary as g
from dashboard.context import Context
from dashboard.style import pct, show, style_fig
from portfolio.metrics import drawdown_series


def render(ctx: Context) -> None:
    st.markdown("A drawdown is the % fall from the highest value reached so far. The chart shows how far each "
                "portfolio was below its previous high at every point, and the table lists every decline with "
                "how long it lasted and how long it took to recover.")
    for name in ctx.port_names:
        st.markdown("- " + ctx.worst_dd_sentence(name))
    focus = st.selectbox("Highlight the worst drawdown of", list(ctx.series), index=0)
    fig = go.Figure()
    for name, r in ctx.series.items():
        dd = drawdown_series(r)
        fig.add_scatter(x=dd.index, y=dd.values, name=name, mode="lines", line=ctx.line_style(name),
                        fill="tozeroy" if name == focus else None,
                        fillcolor="rgba(137,135,129,0.12)", hovertemplate="%{y:.1%}")
    eps = ctx.episodes[focus]
    if not eps.empty:
        e = eps.iloc[0]
        end = e["recovery"] if e["recovered"] else ctx.window.index[-1]
        fig.add_vrect(x0=e["peak"], x1=e["trough"], fillcolor="rgba(137,135,129,0.14)", line_width=0)
        fig.add_vrect(x0=e["trough"], x1=end, fillcolor="rgba(27,175,122,0.10)", line_width=0)
    fig.update_layout(title="Drawdown from previous high (underwater chart)")
    show(style_fig(fig, height=400))
    st.caption(f"Shading marks {focus}'s worst drawdown: grey = falling from the peak to the trough, "
               "green = climbing back to the previous high.")

    min_depth = st.slider("Show declines deeper than", 0.0, 10.0, 1.0, 0.5, format="%.1f%%") / 100
    tbl = eps[eps["depth"] <= -min_depth].copy()
    if tbl.empty:
        st.info(f"No declines deeper than {min_depth:.1%} for {focus} in this period.")
    else:
        tbl = pd.DataFrame({
            "Peak": tbl["peak"].dt.strftime("%b %Y"),
            "Trough": tbl["trough"].dt.strftime("%b %Y"),
            "Recovered": tbl["recovery"].apply(lambda d: d.strftime("%b %Y") if pd.notna(d) else "Not yet"),
            "Depth": tbl["depth"].map(lambda v: pct(v, 1)),
            "Months down": tbl["months_to_trough"].astype(int),
            "Months to recover": tbl["months_to_recover"].map(lambda v: "—" if pd.isna(v) else int(v)),
            "Total months": tbl["total_months"].astype(int),
        })
        st.dataframe(tbl, width="stretch", hide_index=True,
                     column_config={c: st.column_config.Column(help=h) for c, h in g.DRAWDOWN_COLUMNS.items()})
        st.caption("Peak = month-end of the last high before the decline. Recovery = first month-end back at or "
                   "above that high. Total months runs peak → recovery (or peak → end of period if not recovered).")
