"""Performance tab: growth chart, month-by-month calculation, KPIs, metrics table with worked calculations,
calendar-year returns."""

from __future__ import annotations

import html

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard import glossary as g
from dashboard.context import Context
from dashboard.scenarios import FUNDS_BY_CAT, U
from dashboard.style import METRIC_ORDER, MONTH_METRICS, PCT_METRICS, fmt_metric, mon, money, pct, pts, show, style_fig
from portfolio.engine import is_rebalance_month
from portfolio.explain import worked_metrics
from portfolio.metrics import calendar_year_returns, growth_index


def calculation_table(ctx: Context, name: str) -> pd.DataFrame:
    """One row per fund per month (plus a Total row per month) showing how the portfolio's value is built up:
    start value x weight -> holding, x fund return -> gain / loss, -> end holding and drifted end weight."""
    sim = ctx.sims[name]
    window = ctx.window
    funds = [f for c in U.categories for f in FUNDS_BY_CAT[c]]
    value = growth_index(sim["return"], ctx.initial)
    v0, v1 = value.iloc[:-1].to_numpy(), value.iloc[1:].to_numpy()
    w0 = sim.drop(columns="return").reindex(columns=funds).fillna(0.0)
    held0 = w0.mul(v0, axis=0)
    gain = held0 * window[funds]
    held1 = held0 + gain
    ret = window[funds]
    rows = []
    for i in reversed(range(len(window))):  # latest month first
        date = window.index[i]
        month = mon(date)
        rebalanced = "Yes" if is_rebalance_month(date, ctx.rebalance) else "No"
        for j, f in enumerate(funds):
            rows.append({"Month": month, "Fund": U.label(f),
                         "Portfolio value at start": v0[i], "Weight at start": w0.iat[i, j] * 100,
                         "Holding at start": held0.iat[i, j], "Fund return": ret.iat[i, j] * 100,
                         "Gain / loss": gain.iat[i, j], "Holding at end": held1.iat[i, j],
                         "Portfolio value at end": v1[i], "Weight at end": held1.iat[i, j] / v1[i] * 100,
                         "Rebalanced at month-end": rebalanced})
        rows.append({"Month": month, "Fund": "Total",
                     "Portfolio value at start": v0[i], "Weight at start": 100.0, "Holding at start": v0[i],
                     "Fund return": sim["return"].iat[i] * 100, "Gain / loss": v1[i] - v0[i],
                     "Holding at end": v1[i], "Portfolio value at end": v1[i], "Weight at end": 100.0,
                     "Rebalanced at month-end": rebalanced})
    return pd.DataFrame(rows)


def metrics_table_html(table: pd.DataFrame) -> str:
    """The metrics table as HTML, with a hoverable explanation (ⓘ) after each metric's name."""
    head = "".join(f"<th>{html.escape(str(c))}</th>" for c in table.columns)
    body = "".join(
        f"<tr><td>{html.escape(k)}{g.tip(g.METRIC_HELP[k]) if k in g.METRIC_HELP else ''}</td>"
        + "".join(f"<td>{html.escape(str(v))}</td>" for v in row) + "</tr>"
        for k, row in zip(table.index, table.itertuples(index=False))
    )
    return (f'<div class="metrics-wrap"><table class="metrics"><thead><tr><th>Metric</th>{head}</tr></thead>'
            f"<tbody>{body}</tbody></table></div>")


def metrics_table(ctx: Context) -> pd.DataFrame:
    """Every metric (rows) for each portfolio and the benchmark (columns), formatted, plus a Δ column for each
    portfolio after the first showing its difference from the first."""
    series, metrics, port_names = ctx.series, ctx.metrics, ctx.port_names
    order = [k for k in METRIC_ORDER if any(k in metrics[n] for n in series)]
    table = pd.DataFrame({n: [fmt_metric(k, metrics[n].get(k, np.nan)) for k in order] for n in series},
                         index=order)
    a = port_names[0]
    for b in port_names[1:]:
        diffs = []
        for k in order:
            va, vb = metrics[a].get(k, np.nan), metrics[b].get(k, np.nan)
            if pd.isna(va) or pd.isna(vb):
                diffs.append("—")
            elif k in PCT_METRICS:
                diffs.append(pts(vb - va, 2))
            elif k in MONTH_METRICS:
                diffs.append(f"{vb - va:+.0f}")
            else:
                diffs.append(f"{vb - va:+.2f}")
        table[f"Δ {b}"] = diffs
    return table


def worked_table_html(rows: list[dict]) -> str:
    """Each metric's formula and the numbers plugged into it, as an HTML table in the metrics table's style."""
    body = "".join(
        f"<tr><td>{html.escape(r['metric'])}</td><td>{html.escape(r['formula'])}</td>"
        f"<td>{html.escape(r['calculation'])}</td><td>{html.escape(fmt_metric(r['metric'], r['value']))}</td></tr>"
        for r in rows
    )
    return ('<div class="metrics-wrap"><table class="metrics worked"><thead><tr><th>Metric</th><th>Formula</th>'
            f"<th>With the numbers</th><th>Result</th></tr></thead><tbody>{body}</tbody></table></div>")


def worked_calculations(ctx: Context) -> None:
    """Formula and actual numbers for every metric of one portfolio (or the benchmark)."""
    st.markdown("**How each metric is calculated**", help=g.WORKED_CALCULATIONS)
    names = list(ctx.series)
    pick = names[0] if len(names) == 1 else st.selectbox("Show the calculation for", names, key="worked_sel")
    bm = None if pick == ctx.bm_name else ctx.bm
    st.html(worked_table_html(worked_metrics(ctx.series[pick], ctx.rf, bm)))
    st.caption(f"rₜ = {pick}'s return in month t, bₜ = {ctx.bm_name}'s, rfₜ = the risk-free rate ({ctx.rf_label}); "
               "n = number of months; s = sample standard deviation; ∏ = product over the months. "
               "Monthly figures are shown to more decimals than the table above, so results can be checked by hand.")


def calendar_returns(ctx: Context) -> pd.DataFrame:
    """Return in each calendar year (rows) per series (columns); partial first/last years are labelled."""
    cal = pd.DataFrame({n: calendar_year_returns(r) for n, r in ctx.series.items()})
    first_y, last_y = ctx.window.index[0], ctx.window.index[-1]
    cal.index = [
        f"{y}{' (from ' + first_y.strftime('%b') + ')' if y == first_y.year and first_y.month != 1 else ''}"
        f"{' (to ' + last_y.strftime('%b') + ')' if y == last_y.year and last_y.month != 12 else ''}"
        for y in cal.index
    ]
    return cal


def render(ctx: Context) -> None:
    series, metrics, port_names, bm_name = ctx.series, ctx.metrics, ctx.port_names, ctx.bm_name

    fig = go.Figure()
    for name, r in series.items():
        growth = growth_index(r, ctx.initial)
        fig.add_scatter(x=growth.index, y=growth.values, name=name, mode="lines", line=ctx.line_style(name),
                        hovertemplate="%{y:$,.0f}")
    fig.update_layout(title=f"Growth of {money(ctx.initial)}")
    style_fig(fig, yfmt="$,.0f", height=420)
    show(fig)

    if ctx.show_methodology:  # sidebar toggle; hidden in the default client view
        st.markdown("**Month-by-month calculation for every fund**", help=g.CALCULATION_TABLE)
        pick = (port_names[0] if len(port_names) == 1
                else st.selectbox("Portfolio", port_names, key="calc_sel"))
        st.dataframe(calculation_table(ctx, pick), width="stretch", height=420, hide_index=True,
                     column_config={
                         "Month": st.column_config.TextColumn(pinned=True),
                         "Fund": st.column_config.TextColumn(pinned=True),
                         **{c: st.column_config.NumberColumn(format="dollar", help=g.CALC_COLUMNS[c])
                            for c in ("Portfolio value at start", "Holding at start", "Gain / loss",
                                      "Holding at end", "Portfolio value at end")},
                         **{c: st.column_config.NumberColumn(format="%.2f%%", help=g.CALC_COLUMNS[c])
                            for c in ("Weight at start", "Fund return", "Weight at end")},
                         "Rebalanced at month-end": st.column_config.TextColumn(
                             help=g.CALC_COLUMNS["Rebalanced at month-end"]),
                     })
        st.caption(
            f"**{pick}**, starting from {money(ctx.initial)}. For each fund and month: holding at start = portfolio "
            "value at start × weight at start; gain / loss = holding at start × fund return; holding at end = "
            "holding at start + gain / loss; weight at end = holding at end ÷ portfolio value at end. The *Total* row "
            "for each month adds up the funds. Weight at end becomes next month's weight at start, unless the "
            "portfolio is rebalanced at that month-end, in which case it goes back to target. Latest month first; "
            "search or sort with the table's toolbar."
        )

    # Each KPI card's accent border takes its portfolio's chart colour.
    st.html("<style>" + "".join(
        f".st-key-kpi_{ctx.keys[n]} div[data-testid='stMetric'] {{ border-left-color: {ctx.color_of(n)}; }}"
        for n in port_names) + "</style>")
    for name in port_names:
        m, mb = metrics[name], metrics[bm_name]
        st.markdown(f"<span style='color:{ctx.color_of(name)}'>●</span> **{name}** "
                    f"<span style='opacity:.6'>· change shown vs {bm_name}</span>", unsafe_allow_html=True)
        c = st.container(key=f"kpi_{ctx.keys[name]}").columns(5)
        h = g.METRIC_HELP
        c[0].metric("Total return", pct(m["Total Return"]), pts(m["Total Return"] - mb["Total Return"]),
                    help=h["Total Return"])
        ann_delta = m["Annualized Return"] - mb["Annualized Return"]
        c[1].metric("Annualized return", pct(m["Annualized Return"]),
                    None if pd.isna(ann_delta) else pts(ann_delta), help=h["Annualized Return"])
        c[2].metric("Volatility (ann.)", pct(m["Annualized Volatility"]),
                    pts(m["Annualized Volatility"] - mb["Annualized Volatility"]), delta_color="inverse",
                    help=h["Annualized Volatility"])
        c[3].metric("Sharpe ratio", f"{m['Sharpe Ratio']:.2f}",
                    f"{m['Sharpe Ratio'] - mb['Sharpe Ratio']:+.2f}", help=h["Sharpe Ratio"])
        c[4].metric("Max drawdown", pct(m["Max Drawdown"]), pts(m["Max Drawdown"] - mb["Max Drawdown"]),
                    help=h["Max Drawdown"])

    st.markdown("**Performance metrics**")
    st.html(metrics_table_html(metrics_table(ctx)))
    a = port_names[0]
    if len(port_names) > 1:
        st.caption(f"Δ columns show each scenario minus **{a}** (the first scenario).", help=g.DELTA_COLUMNS)
    st.caption(f"Sharpe and Sortino use {ctx.rf_label} as the risk-free rate. Relative metrics (beta, tracking "
               f"error, capture ratios…) are measured against {bm_name}. See the Methodology page for definitions.")
    if ctx.show_methodology:  # sidebar toggle; hidden in the default client view
        worked_calculations(ctx)

    st.markdown("**Calendar-year returns**", help=g.CALENDAR_YEARS)
    cal = calendar_returns(ctx)
    fig = go.Figure()
    for name in cal.columns:
        fig.add_bar(x=cal.index, y=cal[name], name=name, marker_color=ctx.color_of(name),
                    hovertemplate="%{y:.1%}")
    fig.update_layout(barmode="group", bargap=0.25, bargroupgap=0.08)
    show(style_fig(fig, height=340))

    export = pd.DataFrame(series)
    export.index = export.index.strftime("%Y-%m-%d")
    st.download_button("Download monthly returns (CSV)", export.to_csv().encode(),
                       file_name="portfolio_monthly_returns.csv", mime="text/csv")
