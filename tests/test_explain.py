import numpy as np
import pandas as pd
import pytest

from dashboard.style import METRIC_ORDER
from portfolio.builder import to_fractions
from portfolio.data import load_universe
from portfolio.engine import simulate_portfolio
from portfolio.explain import worked_metrics
from portfolio.metrics import compute_metrics

U = load_universe()
BM = U.benchmark_returns["Benchmark_Index1"]
RF = U.benchmark_returns["Benchmark_Index2"]


def balanced() -> pd.Series:
    w = {f: 10 for f in U.mapping["fund"]}  # 10 funds at 10%, one at 0
    w[U.mapping["fund"].iloc[-1]] = 0
    return simulate_portfolio(U.fund_returns, to_fractions(w), "M")["return"]


def assert_matches(r, rf, bm):
    rows = worked_metrics(r, rf, bm)
    m = compute_metrics(r, rf, bm)
    assert rows, "no rows"
    for row in rows:
        k = row["metric"]
        assert k in m, k
        if np.isnan(m[k]):
            assert np.isnan(row["value"]), k
        else:
            assert row["value"] == pytest.approx(m[k], rel=1e-12, abs=1e-15), k
        assert row["formula"] and row["calculation"], k
    return rows


@pytest.mark.parametrize("months", [None, 36, 6])
def test_worked_values_match_compute_metrics(months):
    r = balanced()
    if months:
        r = r.iloc[-months:]
    rows = assert_matches(r, RF.reindex(r.index), BM.reindex(r.index))
    names = [row["metric"] for row in rows]
    assert names == [k for k in METRIC_ORDER if k in names]  # same order as the metrics table
    if months is None:
        assert set(names) == set(METRIC_ORDER)  # every metric in the table is explained


def test_benchmark_itself_and_fixed_rate():
    rows = assert_matches(BM, 0.002, None)  # no benchmark-relative rows, constant risk-free rate
    assert "Beta" not in [row["metric"] for row in rows]


def test_short_period_explains_why_blank():
    r = balanced().iloc[-6:]
    rows = {row["metric"]: row for row in worked_metrics(r, RF.reindex(r.index), BM.reindex(r.index))}
    assert "Not annualized" in rows["Annualized Return"]["calculation"]
    assert np.isnan(rows["Annualized Return"]["value"])


def test_numbers_shown_for_a_hand_checkable_case():
    idx = pd.date_range("2021-01-31", periods=12, freq="ME")
    r = pd.Series([0.01] * 12, index=idx)
    rows = {row["metric"]: row for row in worked_metrics(r, 0.0)}
    assert rows["Total Return"]["calculation"].startswith(f"{1.01 ** 12:.4f} − 1")
    assert rows["Max Drawdown"]["calculation"] == "Never fell below a previous high"
    assert rows["% Positive Months"]["calculation"] == "12 ÷ 12"
