"""PDF client report: the advisor picks which sections to include and downloads one PDF.

The portfolio allocations and the performance section (growth chart plus key statistics vs the benchmark) are
always included; every other section in `OPTIONAL_SECTIONS` is optional. Charts are redrawn with matplotlib (no
browser or headless Chrome needed, so it also works on Streamlit Cloud) using the dashboard's colours, and the
numbers come from the same `Context` and helpers the tabs use, so the PDF matches the screen.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from io import BytesIO
from pathlib import Path
from typing import Callable, Iterable

import matplotlib
import matplotlib.dates as mdates
import numpy as np
import pandas as pd
from fpdf import FPDF, FontFace
from fpdf.enums import TableCellFillMode, XPos, YPos
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.figure import Figure
from matplotlib.patches import Patch
from matplotlib.ticker import FuncFormatter, PercentFormatter

from dashboard.context import Context
from dashboard.scenarios import FUNDS_BY_CAT, U
from dashboard.style import CATEGORY_COLORS, NEUTRAL, SMOOTHED_FUNDS_NOTE, mon, money, pct, pts
from dashboard.tabs.allocation import category_weights, drift_by_category
from dashboard.tabs.performance import calendar_returns, metrics_table
from dashboard.tabs.risk import risk_by_category
from portfolio.metrics import drawdown_series, growth_index, rolling_return, rolling_volatility

FONT_DIR = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
FONT = "DejaVu"  # Unicode font bundled with matplotlib: covers —, Δ, ·, → and ′ used in names and labels
DISCLAIMER = ("Results are historical and illustrative, not a forecast or investment advice. "
              "Prototype built for an interview exercise; not an official Scotiabank product.")
RED = (236, 17, 26)
INK = (51, 51, 51)
MUTED = (110, 110, 110)
RULE = (226, 226, 226)
PANEL = (246, 246, 246)
CHART_TEXT = "#333333"
CHART_GRID = "#E4E3DF"
ROLLING_WINDOW = 12  # months, for the rolling return / volatility section


# --------------------------------------------------------------------------------------
# PDF document
# --------------------------------------------------------------------------------------
class _Report(FPDF):
    def __init__(self) -> None:
        super().__init__(orientation="L", unit="mm", format="letter")
        for style, file in (("", "DejaVuSans.ttf"), ("B", "DejaVuSans-Bold.ttf"),
                            ("I", "DejaVuSans-Oblique.ttf"), ("BI", "DejaVuSans-BoldOblique.ttf")):
            self.add_font(FONT, style, str(FONT_DIR / file))
        self.set_margins(15, 14, 15)
        self.set_auto_page_break(True, margin=16)
        self.set_text_color(*INK)
        self.set_title("Portfolio Performance Report")
        self.set_creator("Portfolio Performance Dashboard")

    @property
    def content_w(self) -> float:
        return self.epw

    @property
    def space_left(self) -> float:
        return self.page_break_trigger - self.get_y()

    def ensure_space(self, height: float) -> None:
        """Start a new page unless `height` mm still fits on this one."""
        if self.space_left < height:
            self.add_page()

    def footer(self) -> None:
        self.set_y(-11)
        self.set_draw_color(*RULE)
        self.line(self.l_margin, self.get_y() - 1.5, self.w - self.r_margin, self.get_y() - 1.5)
        self.set_font(FONT, "", 6.5)
        self.set_text_color(*MUTED)
        self.cell(self.content_w * 0.85, 4, DISCLAIMER)
        self.cell(self.content_w * 0.15, 4, f"Page {self.page_no()} of {{nb}}", align="R")
        self.set_text_color(*INK)

    # Text helpers --------------------------------------------------------------------
    def heading(self, text: str, need: float = 60) -> None:
        """Section heading; moves to a new page first if the section's first block (`need` mm) wouldn't fit."""
        self.ensure_space(need + 12)
        if self.get_y() > self.t_margin + 1:
            self.ln(4)
        self.set_fill_color(*RED)
        self.rect(self.l_margin, self.get_y() + 0.8, 1.4, 5.2, style="F")
        self.set_x(self.l_margin + 3.5)
        self.set_font(FONT, "B", 13)
        self.cell(0, 7, text, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.ln(1)

    def subheading(self, text: str) -> None:
        self.set_font(FONT, "B", 9.5)
        self.cell(0, 6, text, new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    def para(self, text: str, size: float = 8.5, color: tuple[int, int, int] = INK, markdown: bool = False) -> None:
        self.set_font(FONT, "", size)
        self.set_text_color(*color)
        self.multi_cell(0, size * 0.5, text, markdown=markdown, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_text_color(*INK)
        self.ln(1)

    def note(self, text: str) -> None:
        self.para(text, size=7.5, color=MUTED)

    def figure(self, fig: Figure, h: float) -> None:
        """Place a matplotlib figure drawn at the full content width and `h` mm tall."""
        self.ensure_space(h + 2)
        buf = BytesIO()
        fig.savefig(buf, format="png", dpi=220)
        buf.seek(0)
        self.image(buf, x=self.l_margin, w=self.content_w, h=h)
        self.ln(1.5)

    @staticmethod
    def row_h(size: float) -> float:
        """Height of one single-line table row at font `size`."""
        return size * 0.5 + 1.4

    def simple_table(self, header: list[str], rows: list[list[str]], *, col_widths: Iterable[float] | None = None,
              first_col_styles: list[FontFace | None] | None = None, size: float = 8,
              row_styles: list[FontFace | None] | None = None) -> None:
        """A simple striped table: first column left-aligned, the others right-aligned."""
        self.set_font(FONT, "", size)
        self.set_fill_color(255, 255, 255)  # unstriped rows otherwise take the last fill colour used
        widths = tuple(col_widths) if col_widths else None
        aligns = ("LEFT",) + ("RIGHT",) * (len(header) - 1)
        head_style = FontFace(emphasis="BOLD", color=MUTED, fill_color=(255, 255, 255))
        with super().table(col_widths=widths, text_align=aligns, line_height=self.row_h(size) - 1.4, width=self.content_w,
                           borders_layout="HORIZONTAL_LINES", headings_style=head_style,
                           cell_fill_color=PANEL, cell_fill_mode=TableCellFillMode.ROWS,
                           padding=(0.7, 1.6), first_row_as_headings=True) as t:
            hr = t.row()
            for h in header:
                hr.cell(h)
            for i, r in enumerate(rows):
                row_style = row_styles[i] if row_styles else None
                tr = t.row(style=row_style)
                for j, v in enumerate(r):
                    style = first_col_styles[i] if (j == 0 and first_col_styles) else None
                    tr.cell(v, style=style)
        self.ln(2)


# --------------------------------------------------------------------------------------
# Charts (matplotlib, drawn to fit the page at the given size in mm)
# --------------------------------------------------------------------------------------
def _figure(w_mm: float, h_mm: float, ncols: int = 1, nrows: int = 1, **kw) -> tuple[Figure, np.ndarray]:
    fig = Figure(figsize=(w_mm / 25.4, h_mm / 25.4), layout="constrained")
    axes = fig.subplots(nrows, ncols, squeeze=False, **kw)
    for ax in axes.flat:
        ax.tick_params(labelsize=7, colors=CHART_TEXT, length=0)
        ax.grid(axis="y", color=CHART_GRID, linewidth=0.6)
        ax.set_axisbelow(True)
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
        ax.spines["bottom"].set_color("#BBBBBB")
    return fig, axes


def _pct_axis(axis, decimals: int = 0) -> None:
    axis.set_major_formatter(PercentFormatter(xmax=1, decimals=decimals))


def _date_axis(ax) -> None:
    loc = mdates.AutoDateLocator(minticks=4, maxticks=9)
    ax.xaxis.set_major_locator(loc)
    ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(loc))
    ax.margins(x=0.01)


def _legend(fig: Figure, ax, ncol: int | None = None) -> None:
    handles, labels = ax.get_legend_handles_labels()
    if handles:
        fig.legend(handles, labels, loc="outside upper left", ncol=ncol or len(labels), frameon=False, fontsize=7,
                   handlelength=1.8, columnspacing=1.4)


def _title(ax, text: str) -> None:
    ax.set_title(text, loc="left", fontsize=8.5, fontweight="bold", color=CHART_TEXT, pad=6)


def _line_kw(ctx: Context, name: str) -> dict:
    return dict(color=ctx.color_of(name), linewidth=1.4, linestyle=(0, (4, 2)) if name == ctx.bm_name else "-",
                label=name)


def _grid(n: int) -> tuple[int, int]:
    """(rows, cols) for n small multiples: up to 3 per row."""
    cols = min(n, 3) if n != 4 else 2
    return -(-n // cols), cols


# --------------------------------------------------------------------------------------
# Always-included sections
# --------------------------------------------------------------------------------------
def _cover(pdf: _Report, ctx: Context, prepared_for: str, notes: str) -> None:
    pdf.set_fill_color(*RED)
    pdf.rect(0, 0, pdf.w, 3, style="F")
    pdf.set_y(12)
    pdf.set_font(FONT, "B", 20)
    pdf.cell(0, 10, "Portfolio Performance Report", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font(FONT, "", 9.5)
    pdf.set_text_color(*MUTED)
    who = f"Prepared for {prepared_for.strip()}  ·  " if prepared_for.strip() else ""
    today = date.today()
    pdf.cell(0, 6, f"{who}{today:%B} {today.day}, {today.year}", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_text_color(*INK)
    pdf.ln(3)

    settings = [
        ("Analysis period", f"{mon(ctx.window.index[0])} – {mon(ctx.window.index[-1])} ({ctx.n_months} months)"),
        ("Benchmark", ctx.bm_name),
        ("Rebalancing", ctx.reb_label),
        ("Risk-free rate", ctx.rf_label),
        ("Illustrative investment", money(ctx.initial)),
    ]
    pdf.set_fill_color(*PANEL)
    y0 = pdf.get_y()
    box_h = 5 + 9 * -(-len(settings) // 3)
    pdf.rect(pdf.l_margin, y0, pdf.content_w, box_h, style="F")
    col_w = pdf.content_w / 3
    for i, (k, v) in enumerate(settings):
        x = pdf.l_margin + 4 + (i % 3) * col_w
        y = y0 + 3 + (i // 3) * 9
        pdf.set_xy(x, y)
        pdf.set_font(FONT, "", 7)
        pdf.set_text_color(*MUTED)
        pdf.cell(col_w - 6, 3.5, k.upper())
        pdf.set_xy(x, y + 3.6)
        pdf.set_font(FONT, "B", 9)
        pdf.set_text_color(*INK)
        pdf.cell(col_w - 6, 4.5, v)
    pdf.set_y(y0 + box_h + 2)
    if notes.strip():
        pdf.subheading("Advisor notes")
        pdf.para(notes.strip(), size=8.5)


def _allocations(pdf: _Report, ctx: Context) -> None:
    cats = category_weights(ctx)
    names = list(cats.columns)
    # Category mix: one horizontal stacked bar per portfolio.
    h = 10 + 7 * len(names)
    pdf.heading("Portfolio allocations", need=h + 30)
    fig, axes = _figure(pdf.content_w, h)
    ax = axes[0, 0]
    y = np.arange(len(names))
    left = np.zeros(len(names))
    for i, c in enumerate(cats.index):
        vals = cats.loc[c].to_numpy()
        ax.barh(y, vals, left=left, height=0.66, color=CATEGORY_COLORS[i % len(CATEGORY_COLORS)], label=c)
        for yi, (l, v) in enumerate(zip(left, vals)):
            if v >= 0.06:
                ax.text(l + v / 2, yi, f"{v:.0%}", ha="center", va="center", fontsize=7, color="white",
                        fontweight="bold")
        left += vals
    ax.set_yticks(y, names, fontsize=7.5)
    ax.invert_yaxis()
    ax.set_xlim(0, 1)
    _pct_axis(ax.xaxis)
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color=CHART_GRID, linewidth=0.6)
    _legend(fig, ax)
    pdf.figure(fig, h)

    # Fund weights grouped by category, with a subtotal row per category.
    header = ["Fund", *names]
    rows, styles = [], []
    bold = FontFace(emphasis="BOLD")
    for c in U.categories:
        rows.append([c, *[pct(cats.at[c, n], 0) for n in names]])
        styles.append(bold)
        for f in FUNDS_BY_CAT[c]:
            ws = [ctx.weights_of(n).get(f, 0.0) for n in names]
            rows.append([f"    {U.label(f)}", *[pct(w, 0) if w else "—" for w in ws]])
            styles.append(None)
    rows.append(["Total", *["100%"] * len(names)])
    styles.append(bold)
    first = 0.34 if len(names) > 2 else 0.4
    pdf.ensure_space(pdf.row_h(7.5) * min(len(rows) + 1, 8))
    pdf.simple_table(header, rows, col_widths=[first] + [(1 - first) / len(names)] * len(names), size=7.5,
              row_styles=styles)


def _performance(pdf: _Report, ctx: Context) -> None:
    h = 92
    pdf.heading("Performance", need=h + 6)
    pdf.subheading(f"Growth of {money(ctx.initial)}")
    fig, axes = _figure(pdf.content_w, h)
    ax = axes[0, 0]
    for name, r in ctx.series.items():
        g = growth_index(r, ctx.initial)
        ax.plot(g.index, g.values, **_line_kw(ctx, name))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"${v:,.0f}"))
    _date_axis(ax)
    _legend(fig, ax)
    pdf.figure(fig, h)

    pdf.ensure_space(pdf.row_h(8) * (2 * len(ctx.port_names) + 2) + 12)
    pdf.subheading(f"Key statistics vs {ctx.bm_name}")
    keys = [("Total return", "Total Return", "pct"), ("Annualized return", "Annualized Return", "pct"),
            ("Volatility (ann.)", "Annualized Volatility", "pct"), ("Sharpe ratio", "Sharpe Ratio", "ratio"),
            ("Max drawdown", "Max Drawdown", "pct"), ("Ending value", None, "money")]
    mb = ctx.metrics[ctx.bm_name]

    def value(m: dict, key: str | None, kind: str, name: str) -> str:
        if kind == "money":
            return money(growth_index(ctx.series[name], ctx.initial).iloc[-1])
        return pct(m[key]) if kind == "pct" else f"{m[key]:.2f}"

    def delta(m: dict, key: str | None, kind: str, name: str) -> str:
        if kind == "money":
            diff = growth_index(ctx.series[name], ctx.initial).iloc[-1] - \
                growth_index(ctx.series[ctx.bm_name], ctx.initial).iloc[-1]
            return f"{'+' if diff >= 0 else '-'}{money(abs(diff))}"
        return pts(m[key] - mb[key]) if kind == "pct" else f"{m[key] - mb[key]:+.2f}"

    rows, first_styles, row_styles = [], [], []
    for name in ctx.port_names:
        m = ctx.metrics[name]
        rows.append([name, *[value(m, k, kind, name) for _, k, kind in keys]])
        first_styles.append(FontFace(emphasis="BOLD", color=ctx.color_of(name)))
        row_styles.append(None)
        rows.append(["    vs benchmark", *[delta(m, k, kind, name) for _, k, kind in keys]])
        first_styles.append(FontFace(color=MUTED))
        row_styles.append(FontFace(color=MUTED, size_pt=7))
    rows.append([ctx.bm_name, *[value(mb, k, kind, ctx.bm_name) for _, k, kind in keys]])
    first_styles.append(FontFace(emphasis="BOLD", color=ctx.color_of(ctx.bm_name)))
    row_styles.append(None)
    pdf.simple_table(["", *[k[0] for k in keys]], rows, col_widths=[0.22] + [0.13] * len(keys),
              first_col_styles=first_styles, row_styles=row_styles)
    pdf.note(f"Sharpe ratio uses {ctx.rf_label} as the risk-free rate. Volatility and max drawdown: lower is less "
             "risky. Vs benchmark rows show each portfolio minus the benchmark.")


# --------------------------------------------------------------------------------------
# Optional sections
# --------------------------------------------------------------------------------------
def _metrics(pdf: _Report, ctx: Context) -> None:
    table = metrics_table(ctx)
    pdf.heading("Performance metrics", need=pdf.row_h(7.5) * (len(table) + 1) + 8)
    n = len(table.columns)
    first = 0.22
    pdf.simple_table(["Metric", *table.columns], [[k, *row] for k, row in zip(table.index, table.values.tolist())],
              col_widths=[first] + [(1 - first) / n] * n, size=7 if n > 6 else 7.5)
    if len(ctx.port_names) > 1:
        pdf.note(f"Δ columns show each portfolio minus {ctx.port_names[0]} (the first portfolio).")
    pdf.note(f"Sharpe and Sortino use {ctx.rf_label} as the risk-free rate. Relative metrics (beta, tracking error, "
             f"capture ratios…) are measured against {ctx.bm_name}.")


def _calendar(pdf: _Report, ctx: Context) -> None:
    cal = calendar_returns(ctx)
    h = 80
    pdf.heading("Calendar-year returns", need=h)
    fig, axes = _figure(pdf.content_w, h)
    ax = axes[0, 0]
    x = np.arange(len(cal.index))
    width = 0.8 / len(cal.columns)
    for i, name in enumerate(cal.columns):
        ax.bar(x + (i - (len(cal.columns) - 1) / 2) * width, cal[name].values, width * 0.92,
               color=ctx.color_of(name), label=name)
    ax.set_xticks(x, cal.index, fontsize=7)
    ax.axhline(0, color=NEUTRAL, linewidth=0.8)
    _pct_axis(ax.yaxis)
    _legend(fig, ax)
    pdf.figure(fig, h)
    pdf.note("Partial years are labelled with the months covered.")


def _drawdowns(pdf: _Report, ctx: Context) -> None:
    h = 82
    pdf.heading("Drawdowns & recovery", need=h + 20)
    pdf.note("A drawdown is the % fall from the highest value reached so far. The chart shows how far each "
             "portfolio was below its previous high at every point (underwater chart).")
    for name in ctx.port_names:
        pdf.para("•  " + ctx.worst_dd_sentence(name), markdown=True)
    fig, axes = _figure(pdf.content_w, h)
    ax = axes[0, 0]
    focus = ctx.port_names[0]
    for name, r in ctx.series.items():
        dd = drawdown_series(r)
        ax.plot(dd.index, dd.values, **_line_kw(ctx, name))
        if name == focus:
            ax.fill_between(dd.index, dd.values, 0, color=NEUTRAL, alpha=0.15, linewidth=0)
    eps = ctx.episodes[focus]
    if not eps.empty:
        e = eps.iloc[0]
        end = e["recovery"] if e["recovered"] else ctx.window.index[-1]
        ax.axvspan(e["peak"], e["trough"], color=NEUTRAL, alpha=0.16, linewidth=0)
        ax.axvspan(e["trough"], end, color="#1baf7a", alpha=0.10, linewidth=0)
    _pct_axis(ax.yaxis)
    _date_axis(ax)
    _legend(fig, ax)
    pdf.figure(fig, h)
    pdf.note(f"Shading marks {focus}'s worst drawdown: grey = falling from the peak to the trough, green = climbing "
             "back to the previous high.")


def _rolling(pdf: _Report, ctx: Context) -> None:
    h = 78
    pdf.heading(f"Rolling {ROLLING_WINDOW}-month return and volatility", need=h)
    fig, axes = _figure(pdf.content_w, h, ncols=2)
    for ax, fn, title in ((axes[0, 0], rolling_return, f"Rolling {ROLLING_WINDOW}-month return"),
                          (axes[0, 1], rolling_volatility, f"Rolling {ROLLING_WINDOW}-month volatility (annualized)")):
        for name, r in ctx.series.items():
            s = fn(r, ROLLING_WINDOW).dropna()
            ax.plot(s.index, s.values, **_line_kw(ctx, name))
        _title(ax, title)
        _pct_axis(ax.yaxis)
        _date_axis(ax)
    _legend(fig, axes[0, 0])
    pdf.figure(fig, h)


def _risk(pdf: _Report, ctx: Context) -> None:
    names = ctx.port_names
    nrows, ncols = _grid(len(names))
    h = 12 + 50 * nrows
    pdf.heading("Where does the risk come from?", need=h + 10)
    pdf.note("Share of capital in each category vs its share of total portfolio risk (variance), estimated from the "
             "covariance of monthly fund returns over the analysis period. A category whose risk share is far above "
             "its capital share is driving most of the ups and downs.")
    fig, axes = _figure(pdf.content_w, h, ncols=ncols, nrows=nrows)
    y = np.arange(len(U.categories))
    for ax, name in zip(axes.flat, names):
        cap, risk = risk_by_category(ctx, name)
        ax.barh(y - 0.18, cap.values, 0.34, color=NEUTRAL, label="Share of capital")
        ax.barh(y + 0.18, risk.values, 0.34, color=ctx.color_of(name), label="Share of risk")
        ax.set_yticks(y, U.categories, fontsize=7)
        ax.invert_yaxis()
        _pct_axis(ax.xaxis)
        ax.grid(axis="y", visible=False)
        ax.grid(axis="x", color=CHART_GRID, linewidth=0.6)
        _title(ax, name)
    for ax in list(axes.flat)[len(names):]:
        ax.set_visible(False)
    handles = [Patch(color=NEUTRAL, label="Share of capital"),
               Patch(color="#555555", label="Share of risk (portfolio colour)")]
    fig.legend(handles=handles, loc="outside upper left", ncol=2, frameon=False, fontsize=7)
    pdf.figure(fig, h)


def _correlation(pdf: _Report, ctx: Context) -> None:
    h = 125
    pdf.heading("Correlation of monthly returns", need=h)
    corr = ctx.window.rename(columns=U.label).join(ctx.bm.rename(ctx.bm_name)).corr()
    fig = Figure(figsize=(pdf.content_w / 25.4, h / 25.4), layout="constrained")
    ax = fig.subplots()
    cmap = LinearSegmentedColormap.from_list("rwb", ["#e34948", "#f0efec", "#2a78d6"])
    im = ax.imshow(corr.values, cmap=cmap, vmin=-1, vmax=1, aspect="auto")
    ax.set_xticks(range(len(corr)), corr.columns, rotation=35, ha="right", fontsize=6.5)
    ax.set_yticks(range(len(corr)), corr.index, fontsize=6.5)
    for i in range(len(corr)):
        for j in range(len(corr)):
            v = corr.values[i, j]
            ax.text(j, i, f"{v:.2f}", ha="center", va="center", fontsize=6,
                    color="white" if abs(v) > 0.65 else CHART_TEXT)
    ax.tick_params(length=0, colors=CHART_TEXT)
    for s in ax.spines.values():
        s.set_visible(False)
    fig.colorbar(im, ax=ax, shrink=0.8, pad=0.01).ax.tick_params(labelsize=6.5)
    pdf.figure(fig, h)
    pdf.note(SMOOTHED_FUNDS_NOTE)


def _drift(pdf: _Report, ctx: Context) -> None:
    names = ctx.port_names
    nrows, ncols = _grid(len(names))
    h = 12 + 52 * nrows
    pdf.heading("How weights drifted between rebalances", need=h)
    fig, axes = _figure(pdf.content_w, h, ncols=ncols, nrows=nrows, sharey=True)
    for ax, name in zip(axes.flat, names):
        by_cat = drift_by_category(ctx, name)
        for i, c in enumerate(by_cat.columns):
            ax.plot(by_cat.index, by_cat[c].values, color=CATEGORY_COLORS[i % len(CATEGORY_COLORS)], linewidth=1.3,
                    label=c)
        _title(ax, name)
        _pct_axis(ax.yaxis)
        _date_axis(ax)
    for ax in list(axes.flat)[len(names):]:
        ax.set_visible(False)
    _legend(fig, axes[0, 0])
    pdf.figure(fig, h)
    pdf.note(f"Beginning-of-month category weights with {ctx.reb_label.lower()} rebalancing. Between rebalances "
             "weights drift with performance; at each rebalance they go back to target.")


@dataclass(frozen=True)
class Section:
    key: str
    label: str
    render: Callable[[_Report, Context], None]
    unavailable: Callable[[Context], str | None] = lambda ctx: None  # reason the section can't be included


OPTIONAL_SECTIONS: list[Section] = [
    Section("metrics", "Full performance metrics table", _metrics),
    Section("calendar", "Calendar-year returns", _calendar),
    Section("drawdowns", "Drawdowns & recovery", _drawdowns),
    Section("rolling", f"Rolling {ROLLING_WINDOW}-month return and volatility", _rolling,
            lambda ctx: (f"needs more than {ROLLING_WINDOW} months in the analysis period"
                         if ctx.n_months <= ROLLING_WINDOW else None)),
    Section("risk", "Risk contribution vs capital by category", _risk),
    Section("correlation", "Fund correlation heatmap", _correlation),
    Section("drift", "Weight drift between rebalances", _drift,
            lambda ctx: "weights don't drift with monthly rebalancing" if ctx.rebalance == "M" else None),
]
SECTION_KEYS = [s.key for s in OPTIONAL_SECTIONS]


def build_pdf(ctx: Context, sections: Iterable[str] = (), *, prepared_for: str = "", notes: str = "") -> bytes:
    """The report as PDF bytes: allocations and performance, then the chosen optional sections in a fixed order.

    Unknown or unavailable section keys are skipped.
    """
    if not ctx.port_names:
        raise ValueError("No complete portfolio to report on.")
    chosen = set(sections)
    unknown = chosen - set(SECTION_KEYS)
    if unknown:
        raise ValueError(f"Unknown report sections: {sorted(unknown)}")
    pdf = _Report()
    pdf.add_page()
    _cover(pdf, ctx, prepared_for, notes)
    _allocations(pdf, ctx)
    _performance(pdf, ctx)
    for s in OPTIONAL_SECTIONS:
        if s.key in chosen and not s.unavailable(ctx):
            s.render(pdf, ctx)
    return bytes(pdf.output())


def file_name(ctx: Context, prepared_for: str = "") -> str:
    who = re.sub(r"[^A-Za-z0-9]+", "_", prepared_for).strip("_")
    return f"portfolio_report{'_' + who if who else ''}_{date.today():%Y-%m-%d}.pdf"
