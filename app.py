"""Portfolio Performance Dashboard — Streamlit entry point.

Run with:  streamlit run app.py

This script runs top to bottom on every interaction: page setup, the sidebar settings, the calculations
(collected into one `Context`), then the top navigation runs the selected tab from `dashboard/tabs/`.
"""

from __future__ import annotations

import html
from pathlib import Path

import pandas as pd
import streamlit as st

from dashboard import scenarios as sc
from dashboard.context import Context
from dashboard.export import export_button
from dashboard.style import apply_page_css, mon
from dashboard.tabs import allocation, drawdowns, methodology, performance, portfolios, profile, risk
from portfolio.builder import category_totals, to_fractions
from portfolio.engine import REBALANCE_OPTIONS, available_window, simulate_portfolio
from portfolio.metrics import compute_metrics, drawdown_episodes

ASSETS = Path(__file__).parent / "assets"
LOGO = next((p for p in (ASSETS / n for n in ("logo.svg", "scotiabank_logo.svg", "logo.png", "scotiabank_logo.png"))
             if p.exists()), None)

st.set_page_config(page_title="Portfolio Performance Dashboard", page_icon=str(LOGO) if LOGO else "📈",
                   layout="wide", initial_sidebar_state="auto")  # auto: open on desktop, closed on phones
LONG_LOGO = next((p for p in (ASSETS / "long_logo_wealth.svg", ASSETS / "long_logo.png") if p.exists()), None)
# Sidebar expanded -> full wordmark (long_logo); sidebar collapsed -> compact "S" mark (logo).
if LONG_LOGO or LOGO:
    st.logo(str(LONG_LOGO or LOGO), size="large", icon_image=str(LOGO) if LOGO else None)
apply_page_css()

U = sc.U
names, scenarios, colors, incomplete = sc.collect()

# Filled at the end of the script, once the Portfolios page exists to link to.
portfolio_summary = st.sidebar.container()

# --------------------------------------------------------------------------------------
# Sidebar: global settings
# --------------------------------------------------------------------------------------
with st.sidebar:
    st.header("Settings")

    bm_options = [*U.benchmarks, "Custom blend"]
    bm_choice = st.selectbox("Benchmark", bm_options, index=0)
    if bm_choice == "Custom blend":
        b1, b2 = U.benchmarks[:2]
        w1 = st.slider(f"% {b1} (rest in {b2})", 0, 100, 60, step=5)
        bm_name = f"Blend {w1}% {b1.replace('Benchmark_', '')} / {100 - w1}% {b2.replace('Benchmark_', '')}"
        bm_full = (w1 / 100 * U.benchmark_returns[b1] + (1 - w1 / 100) * U.benchmark_returns[b2]).rename(bm_name)
    else:
        bm_name = bm_choice
        bm_full = U.benchmark_returns[bm_choice].rename(bm_name)

    reb_label = st.selectbox("Rebalancing", list(REBALANCE_OPTIONS), index=0,
                             help="How often holdings are reset to their target weights. "
                                  "Between rebalances weights drift with performance.")
    rebalance = REBALANCE_OPTIONS[reb_label]

    rf_choice = st.radio("Risk-free rate (for Sharpe/Sortino)",
                         ["Benchmark_Index2 (cash proxy)", "Fixed annual rate"], index=0,
                         help="Benchmark_Index2 behaves like a cash / T-bill index "
                              "(≈0.2% per month with very low volatility), so by default it is used "
                              "as the month-by-month risk-free rate.")
    if rf_choice == "Fixed annual rate":
        rf_annual = st.number_input("Annual risk-free rate %", 0.0, 10.0, 2.0, step=0.25) / 100
        rf_full = pd.Series((1 + rf_annual) ** (1 / 12) - 1, index=U.fund_returns.index)
        rf_label = f"{rf_annual:.2%} p.a."
    else:
        rf_full = U.benchmark_returns[U.benchmarks[-1]]
        rf_label = "Benchmark_Index2"

    initial = st.number_input("Illustrative investment ($)", 1_000, 1_000_000_000, 1_000_000, step=100_000)

    if U.warnings:
        with st.expander("⚠️ Data quality notes", expanded=True):
            for w in U.warnings:
                st.write("• " + w)
    st.caption(f"Data: {len(U.mapping)} funds · {mon(U.fund_returns.index.min())} – "
               f"{mon(U.fund_returns.index.max())} · monthly returns")


# --------------------------------------------------------------------------------------
# Analysis window
# --------------------------------------------------------------------------------------
# Funds held by any complete portfolio (the Balanced preset's funds if none is complete yet).
all_weights = (pd.concat([w for _, w in scenarios.values()], axis=1).fillna(0).max(axis=1) if scenarios
               else to_fractions(sc.PRESET_WEIGHTS[sc.DEFAULT_PRESET]))
avail_start, avail_end = available_window(U.fund_returns, all_weights, bm_full, rf_full)
avail_months = list(U.fund_returns.loc[avail_start:avail_end].index)

with st.sidebar:
    st.divider()
    st.subheader("Analysis period")
    period = st.radio("Period", ["1Y", "3Y", "5Y", "Max", "Custom"], index=3, horizontal=True,
                      label_visibility="collapsed")
    if period == "Custom":
        start_m, end_m = st.select_slider("Months included", options=avail_months,
                                          value=(avail_months[0], avail_months[-1]), format_func=mon)
    else:
        end_m = avail_months[-1]
        n = {"1Y": 12, "3Y": 36, "5Y": 60}.get(period, len(avail_months))
        start_m = avail_months[max(0, len(avail_months) - n)]
    st.caption(f"{mon(start_m)} → {mon(end_m)}")

window = U.fund_returns.loc[start_m:end_m]
if len(window) < 3:
    st.error("Please choose an analysis period of at least 3 months.")
    st.stop()

bm = bm_full.loc[start_m:end_m]
rf = rf_full.loc[start_m:end_m]

# --------------------------------------------------------------------------------------
# Calculations
# --------------------------------------------------------------------------------------
series: dict[str, pd.Series] = {}  # display name -> monthly returns
sims: dict[str, pd.DataFrame] = {}
keys: dict[str, str] = {}  # display name -> color key
for k, (name, w) in scenarios.items():
    sim = simulate_portfolio(window, w, rebalance)
    sims[name] = sim
    series[name] = sim["return"].rename(name)
    keys[name] = k
series[bm_name] = bm
keys[bm_name] = "BM"

ctx = Context(
    names=names, scenarios=scenarios, colors=colors,
    bm_name=bm_name, rf_label=rf_label, reb_label=reb_label, rebalance=rebalance, initial=initial,
    window=window, bm=bm, rf=rf,
    series=series, sims=sims, keys=keys,
    metrics={name: compute_metrics(r, rf, None if name == bm_name else bm) for name, r in series.items()},
    episodes={name: drawdown_episodes(r) for name, r in series.items()},
)

# --------------------------------------------------------------------------------------
# Top navigation: one tab per module in dashboard/tabs/
# --------------------------------------------------------------------------------------
def tab(module, **kwargs) -> st.Page:
    return st.Page(lambda: module.render(ctx), **kwargs)


PAGES = [
    tab(portfolios, title="Portfolios", icon=":material/tune:", url_path="portfolios"),
    tab(performance, title="Performance", icon=":material/show_chart:", url_path="performance", default=True),
    tab(drawdowns, title="Drawdowns & recovery", icon=":material/trending_down:", url_path="drawdowns"),
    tab(risk, title="Risk", icon=":material/shield:", url_path="risk"),
    tab(allocation, title="Allocation & funds", icon=":material/donut_small:", url_path="allocation"),
    tab(profile, title="Risk profile", icon=":material/assignment_ind:", url_path="risk-profile"),
    tab(methodology, title="Methodology", icon=":material/menu_book:", url_path="methodology"),
]
current = st.navigation(PAGES, position="top")

with portfolio_summary:
    st.header("Portfolios")
    for sid in st.session_state["scenario_ids"]:
        cats = category_totals(st.session_state[f"{sid}_w"], sc.FUNDS_BY_CAT)
        total = sum(cats.values())
        flag = f" ⚠️ {total}%, not in results" if total != 100 else ""
        st.markdown(f"<span style='color:{colors[sid]}'>●</span> **{html.escape(names[sid])}** "
                    f"<span style='opacity:.7'>· {' / '.join(str(v) for v in cats.values())}{flag}</span>",
                    unsafe_allow_html=True)
    st.caption("Equity % / Fixed Income % / Alternatives %")
    if current.url_path != "portfolios":
        st.page_link(PAGES[0], label="Edit portfolios", icon=":material/edit:")
    export_button(ctx)
    st.divider()

st.title(current.title)
if current.title != "Methodology":
    st.caption(f"{mon(window.index[0])} – {mon(window.index[-1])} ({ctx.n_months} months) · vs {bm_name} · "
               f"{reb_label.lower()} rebalancing · edit portfolios on the Portfolios tab, settings in the sidebar")
if current.url_path in ("portfolios", "risk-profile", "methodology"):
    current.run()
elif not ctx.port_names:
    st.info("No portfolio adds up to 100% yet, so there are no results to show. Finish one on the Portfolios tab.")
    st.page_link(PAGES[0], label="Go to Portfolios", icon=":material/tune:")
else:
    if incomplete:
        st.caption(f"⚠️ Not shown because the weights don't add up to 100%: {', '.join(incomplete)}.")
    current.run()

st.divider()
st.caption("Prototype built for an interview exercise. Not an official Scotiabank product. Results are historical "
           "and illustrative, not a forecast or investment advice.")
