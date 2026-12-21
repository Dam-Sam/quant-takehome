"""Colours, page CSS, number formatting and chart helpers shared by every tab."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# Scenario colours in slot order (Scotia red first), benchmark always dashed aqua. The sequence
# red, blue, yellow, violet, green, aqua passes the dataviz palette validator (adjacent CVD ΔE ≥ 15).
SCENARIO_COLORS = ["#EC111A", "#2a78d6", "#eda100", "#6250d6", "#008300"]
BENCHMARK_COLOR = "#1baf7a"
CATEGORY_COLORS = ["#EC111A", "#2a78d6", "#1baf7a"]
NEUTRAL = "#a8a69e"
GRID = "rgba(137,135,129,0.25)"

SMOOTHED_FUNDS_NOTE = (
    "Funds 2–4 (private equity, credit, infrastructure) report the same return for three "
    "consecutive months — quarterly figures spread evenly. That smoothing understates their "
    "volatility and drawdowns, which flatters the risk metrics of portfolios that hold a lot of "
    "Alternatives."
)

PCT_METRICS = {
    "Total Return", "Annualized Return", "Annualized Volatility", "Max Drawdown", "Best Month",
    "Worst Month", "% Positive Months", "Monthly VaR 95%", "Monthly CVaR 95%",
    "Excess Return vs Benchmark (ann.)", "Tracking Error", "Upside Capture", "Downside Capture",
}
MONTH_METRICS = {"Months", "Max DD Months to Trough", "Max DD Months to Recover"}
METRIC_ORDER = [
    "Total Return", "Annualized Return", "Annualized Volatility", "Sharpe Ratio", "Sortino Ratio",
    "Max Drawdown", "Max DD Months to Trough", "Max DD Months to Recover", "Calmar Ratio",
    "Best Month", "Worst Month", "% Positive Months", "Monthly VaR 95%", "Monthly CVaR 95%",
    "Excess Return vs Benchmark (ann.)", "Beta", "Correlation", "Tracking Error",
    "Information Ratio", "Upside Capture", "Downside Capture",
]

# Scotiabank-style chrome: red top rule, red accents on tabs/headings, light-grey cards.
PAGE_CSS = """
    <style>
    header[data-testid="stHeader"] { border-top: 4px solid #EC111A; }
    h1 { letter-spacing: -0.01em; padding-top: 0.25rem; }
    /* Streamlit's default top padding (~6rem) leaves a large gap under the top nav bar. */
    [data-testid="stMainBlockContainer"] { padding-top: 4rem; }
    div[data-testid="stMetric"] { background: #F6F6F6; border-radius: 6px; padding: 10px 14px;
                                  border-left: 4px solid #EC111A; }
    .st-key-add_scenario button { border: 2px dashed #C9C9C9; background: transparent; min-height: 54px;
                                  color: #555; font-weight: 600; }
    .st-key-add_scenario button:hover:enabled { border-color: #EC111A; color: #EC111A; background: #FFF5F5; }
    [data-testid="stExpander"] details { border-radius: 6px; }
    [data-testid="stExpander"] summary p { font-size: 1.02rem; }
    /* Sidebar logo: Streamlit caps logos at ~2rem tall, too small for the two-line wordmark. */
    [data-testid="stSidebarLogo"] { height: 3rem; max-width: 100%; margin-top: 1.1rem; }
    [data-testid="stSidebarHeader"] { height: auto; margin-bottom: 1.25rem; padding-bottom: 1rem; border-bottom: 1px solid #E2E2E2; }
    /* Tighter sidebar: smaller divider margins and less space above section headings. */
    [data-testid="stSidebar"] hr { margin: 0.4rem 0; }
    [data-testid="stSidebar"] h2, [data-testid="stSidebar"] h3 { padding-top: 0.25rem; padding-bottom: 0.25rem; }
    /* Narrow screens: side-by-side columns wrap onto the next line instead of squeezing. Each column keeps a readable
       minimum width (charts 320px, KPI tiles 150px); below that it takes the full width. */
    [data-testid="stMainBlockContainer"] [data-testid="stColumn"] { min-width: min(100%, 320px); }
    [data-testid="stMainBlockContainer"] [class*="st-key-kpi_"] [data-testid="stColumn"] { min-width: min(100%, 150px); }
    /* Portfolio cards (each wrapped in an element div by Streamlit): ~250px side by side, full width on phones. */
    .st-key-cards > div { flex: 0 1 250px; min-width: 220px; }
    @media (max-width: 640px) { .st-key-cards > div { flex: 1 1 100%; } }
    /* Hoverable ⓘ explanations (dashboard/glossary.py: tip). */
    .tip { position: relative; display: inline-flex; align-items: center; justify-content: center;
           width: 15px; height: 15px; margin-left: 6px; border: 1px solid #9A9A9A; border-radius: 50%;
           font: italic 600 10px/1 Georgia, serif; color: #6B6B6B; cursor: help; vertical-align: middle; }
    .tip:hover, .tip:focus { border-color: #EC111A; color: #EC111A; outline: none; }
    .tip .tip-text { display: none; position: absolute; left: -12px; top: calc(100% + 6px); width: 290px;
                     max-width: 75vw; padding: 8px 10px; background: #262730; color: #FFF; border-radius: 6px;
                     font: 400 0.8rem/1.45 system-ui, -apple-system, "Segoe UI", sans-serif; text-align: left;
                     white-space: normal; z-index: 1000; box-shadow: 0 4px 12px rgba(0,0,0,.18); }
    .tip:hover .tip-text, .tip:focus .tip-text { display: block; }
    /* Performance metrics table (HTML so each row can carry a tip). */
    .metrics-wrap { width: 100%; }
    @media (max-width: 900px) { .metrics-wrap { overflow-x: auto; padding-bottom: 140px; margin-bottom: -140px; } }
    table.metrics { border-collapse: collapse; width: 100%; font-size: 0.875rem; }
    table.metrics th, table.metrics td { padding: 6px 10px; border-bottom: 1px solid #E6E6E6; text-align: right;
                                         white-space: nowrap; }
    table.metrics th:first-child, table.metrics td:first-child { text-align: left; }
    table.metrics thead th { font-weight: 600; color: #555; border-bottom: 2px solid #D0D0D0; }
    table.metrics tbody tr:hover { background: #FAFAFA; }
    /* Worked calculations: formulas and numbers wrap; only the result column stays right-aligned. */
    table.metrics.worked td, table.metrics.worked th { white-space: normal; text-align: left; vertical-align: top; }
    table.metrics.worked td:last-child, table.metrics.worked th:last-child { text-align: right; white-space: nowrap; }
    table.metrics.worked td:nth-child(2), table.metrics.worked td:nth-child(3) {
        font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 0.8rem; }
    @media (max-width: 900px) { table.metrics.worked { min-width: 760px; } }
    </style>
    """


def apply_page_css() -> None:
    st.markdown(PAGE_CSS, unsafe_allow_html=True)


# --------------------------------------------------------------------------------------
# Formatting
# --------------------------------------------------------------------------------------
def pct(x: float, d: int = 1) -> str:
    return "—" if x is None or pd.isna(x) else f"{x * 100:.{d}f}%"


def pts(x: float, d: int = 1) -> str:
    return "—" if pd.isna(x) else f"{x * 100:+.{d}f} pts"


def money(x: float) -> str:
    return f"${x:,.0f}"


def mon(d: pd.Timestamp) -> str:
    return d.strftime("%b %Y")


def fmt_metric(name: str, v: float) -> str:
    if v is None or pd.isna(v):
        return "—"
    if name in PCT_METRICS:
        return pct(v, 2)
    if name in MONTH_METRICS:
        return f"{int(v)}"
    return f"{v:.2f}"


# --------------------------------------------------------------------------------------
# Charts
# --------------------------------------------------------------------------------------
def style_fig(fig: go.Figure, *, yfmt: str = ".0%", height: int = 380, hover: str = "x unified") -> go.Figure:
    fig.update_layout(
        height=height,
        margin=dict(l=8, r=8, t=76 if fig.layout.title.text else 36, b=8),
        title=dict(x=0, xanchor="left", y=1, yref="container", yanchor="top", pad=dict(t=8)),
        hovermode=hover,
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="left", x=0, title=None),
        font=dict(family="system-ui, -apple-system, Segoe UI, sans-serif"),
    )
    fig.update_xaxes(showgrid=False)
    fig.update_yaxes(tickformat=yfmt, gridcolor=GRID, zerolinecolor=NEUTRAL)
    return fig


def show(fig: go.Figure) -> None:
    st.plotly_chart(fig, width="stretch", config={"displaylogo": False})
