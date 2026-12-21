"""PDF report: always-included sections, optional sections, and edge cases."""

import pandas as pd
import pytest

from dashboard.context import Context
from dashboard.report import OPTIONAL_SECTIONS, SECTION_KEYS, build_pdf, file_name
from dashboard.scenarios import PRESET_WEIGHTS, U
from dashboard.style import BENCHMARK_COLOR, SCENARIO_COLORS
from portfolio.builder import to_fractions
from portfolio.engine import simulate_portfolio
from portfolio.metrics import compute_metrics, drawdown_episodes

BALANCED, GROWTH, CONSERVATIVE = (p for p in PRESET_WEIGHTS if p.split()[0] in ("Balanced", "Growth", "Conservative"))


def make_context(presets=(BALANCED,), rebalance="M", months=None, names=None) -> Context:
    """A Context built the way app.py builds it, for the given model allocations."""
    window = U.fund_returns.dropna()
    if months:
        window = window.iloc[-months:]
    bm_name = U.benchmarks[0]
    bm = U.benchmark_returns[bm_name].loc[window.index]
    rf = U.benchmark_returns[U.benchmarks[-1]].loc[window.index]
    names = names or [f"Portfolio {i + 1}" for i in range(len(presets))]
    scenarios = {f"s{i + 1}": (n, to_fractions(PRESET_WEIGHTS[p])) for i, (n, p) in enumerate(zip(names, presets))}
    colors = {"BM": BENCHMARK_COLOR, **{sid: SCENARIO_COLORS[i] for i, sid in enumerate(scenarios)}}
    series, sims, keys = {}, {}, {}
    for sid, (name, w) in scenarios.items():
        sims[name] = simulate_portfolio(window, w, rebalance)
        series[name] = sims[name]["return"].rename(name)
        keys[name] = sid
    series[bm_name] = bm.rename(bm_name)
    keys[bm_name] = "BM"
    return Context(
        names={sid: n for sid, (n, _) in scenarios.items()}, scenarios=scenarios, colors=colors,
        bm_name=bm_name, rf_label=U.benchmarks[-1], reb_label="Quarterly" if rebalance != "M" else "Monthly",
        rebalance=rebalance, initial=1_000_000, window=window, bm=bm, rf=rf, series=series, sims=sims, keys=keys,
        metrics={n: compute_metrics(r, rf, None if n == bm_name else bm) for n, r in series.items()},
        episodes={n: drawdown_episodes(r) for n, r in series.items()},
    )


def pdf_text(data: bytes) -> str:
    from pypdf import PdfReader  # noqa: PLC0415 — test-only dependency
    import io
    return "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(data)).pages)


def test_minimal_report_has_required_sections_only():
    ctx = make_context()
    data = build_pdf(ctx)
    assert data.startswith(b"%PDF")
    text = pdf_text(data)
    for must in ("Portfolio Performance Report", "Portfolio allocations", "Performance",
                 "Key statistics", "Portfolio 1", ctx.bm_name):
        assert must in text, must
    for optional in ("Calendar-year returns", "Correlation of monthly returns", "Drawdowns & recovery"):
        assert optional not in text


def test_every_optional_section_with_several_portfolios():
    ctx = make_context((BALANCED, GROWTH, CONSERVATIVE, BALANCED), rebalance="Q",
                       names=["Core — 40/20/40", "Growth Δ", "Conservative", "Core copy"])
    text = pdf_text(build_pdf(ctx, SECTION_KEYS, prepared_for="Jane Client", notes="Discussed retirement goals."))
    for must in ("Prepared for Jane Client", "Discussed retirement goals.", "Performance metrics",
                 "Calendar-year returns", "Drawdowns & recovery", "Rolling 12-month", "Where does the risk come from",
                 "Correlation of monthly returns", "How weights drifted", "Δ Growth Δ"):
        assert must in text, must


def test_unavailable_sections_are_skipped():
    ctx = make_context(months=10)  # monthly rebalancing, too short for 12-month rolling stats
    unavailable = {s.key for s in OPTIONAL_SECTIONS if s.unavailable(ctx)}
    assert unavailable == {"rolling", "drift"}
    text = pdf_text(build_pdf(ctx, SECTION_KEYS))
    assert "Rolling 12-month" not in text and "How weights drifted" not in text
    assert "Calendar-year returns" in text


def test_rejects_unknown_section_and_empty_context():
    ctx = make_context()
    with pytest.raises(ValueError, match="Unknown"):
        build_pdf(ctx, ["nope"])
    empty = make_context()
    empty.series = {empty.bm_name: empty.series[empty.bm_name]}
    with pytest.raises(ValueError, match="No complete portfolio"):
        build_pdf(empty)


def test_file_name():
    ctx = make_context()
    assert file_name(ctx).startswith("portfolio_report_") and file_name(ctx).endswith(".pdf")
    assert "_Jane_O_Neil_" in file_name(ctx, "Jane O'Neil")
    assert pd.Timestamp.today().strftime("%Y-%m-%d") in file_name(ctx)
