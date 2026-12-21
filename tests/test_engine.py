import numpy as np
import pandas as pd
import pytest

from portfolio.data import load_universe
from portfolio.engine import available_window, resolve_fund_weights, risk_contributions, simulate_portfolio
from portfolio.metrics import calendar_year_returns, compute_metrics, drawdown_episodes, growth_index

IDX = pd.date_range("2021-01-31", periods=4, freq="ME")


def test_resolve_equal_weight_within_category():
    w = resolve_fund_weights({"Eq": 60, "FI": 40}, {"Eq": ["a", "b", "c"], "FI": ["d"]})
    assert w.sum() == pytest.approx(1)
    assert w["a"] == pytest.approx(0.2) and w["d"] == pytest.approx(0.4)


def test_resolve_custom_and_zero_fallback():
    w = resolve_fund_weights({"Eq": 1, "FI": 1}, {"Eq": ["a", "b"], "FI": ["c", "d"]},
                             {"Eq": {"a": 3, "b": 1}, "FI": {"c": 0, "d": 0}})
    assert w["a"] == pytest.approx(0.375) and w["b"] == pytest.approx(0.125)
    assert w["c"] == pytest.approx(0.25)  # all-zero custom split falls back to equal


def test_monthly_rebalance_is_weighted_average():
    r = pd.DataFrame({"a": [0.10, -0.05, 0.02, 0.0], "b": [0.0, 0.01, 0.03, -0.02]}, index=IDX)
    w = pd.Series({"a": 0.5, "b": 0.5})
    out = simulate_portfolio(r, w, "M")["return"]
    np.testing.assert_allclose(out, r.mean(axis=1))


def test_buy_and_hold_equals_weighted_wealth():
    r = pd.DataFrame({"a": [0.10, -0.05, 0.02, 0.0], "b": [0.0, 0.01, 0.03, -0.02]}, index=IDX)
    w = pd.Series({"a": 0.3, "b": 0.7})
    port = simulate_portfolio(r, w, None)["return"]
    expected = 0.3 * (1 + r["a"]).prod() + 0.7 * (1 + r["b"]).prod()
    assert (1 + port).prod() == pytest.approx(expected)


def test_quarterly_resets_after_march():
    idx = pd.date_range("2021-02-28", periods=3, freq="ME")  # Feb, Mar, Apr
    r = pd.DataFrame({"a": [0.5, 0.0, 0.0], "b": [0.0, 0.0, 0.0]}, index=idx)
    sim = simulate_portfolio(r, pd.Series({"a": 0.5, "b": 0.5}), "Q")
    assert sim.loc[idx[1], "a"] == pytest.approx(0.6)  # drifted in March
    assert sim.loc[idx[2], "a"] == pytest.approx(0.5)  # reset after March


def test_metrics_known_values():
    r = pd.Series([0.01] * 12, index=pd.date_range("2021-01-31", periods=12, freq="ME"))
    m = compute_metrics(r, risk_free=0.0)
    assert m["Total Return"] == pytest.approx(1.01 ** 12 - 1)
    assert m["Annualized Return"] == pytest.approx(1.01 ** 12 - 1)
    assert m["Annualized Volatility"] == pytest.approx(0)
    assert m["Max Drawdown"] == 0


def test_no_annualized_returns_under_a_year():
    idx = pd.date_range("2021-01-31", periods=6, freq="ME")
    r, b = pd.Series([0.01, -0.02, 0.03, 0.01, 0.02, -0.01], idx), pd.Series([0.02, -0.01, 0.01, 0.0, 0.01, 0.0], idx)
    m = compute_metrics(r, risk_free=0.0, benchmark=b)
    assert m["Total Return"] == pytest.approx((1 + r).prod() - 1)  # still reported
    for k in ("Annualized Return", "Calmar Ratio", "Excess Return vs Benchmark (ann.)", "Information Ratio",
              "Upside Capture", "Downside Capture"):
        assert np.isnan(m[k]), k
    assert m["Annualized Volatility"] > 0 and not np.isnan(m["Sharpe Ratio"])
    # From 12 months on, the annualized figures come back.
    m12 = compute_metrics(pd.concat([r, r.set_axis(idx + pd.DateOffset(months=6))]), risk_free=0.0)
    assert m12["Annualized Return"] == pytest.approx((1 + r).prod() ** 2 - 1)


def test_drawdown_and_recovery():
    r = pd.Series([0.10, -0.20, 0.0, 0.25, 0.05], index=pd.date_range("2021-01-31", periods=5, freq="ME"))
    eps = drawdown_episodes(r)
    assert len(eps) == 1
    e = eps.iloc[0]
    assert e["depth"] == pytest.approx(-0.20)
    assert e["peak"] == pd.Timestamp("2021-01-31")
    assert e["trough"] == pd.Timestamp("2021-02-28")
    assert e["recovery"] == pd.Timestamp("2021-04-30")  # 1.1*0.8*1.25 = 1.1
    assert e["months_to_trough"] == 1 and e["months_to_recover"] == 2


def test_unrecovered_drawdown_from_first_month():
    r = pd.Series([-0.1, 0.05], index=pd.date_range("2021-01-31", periods=2, freq="ME"))
    e = drawdown_episodes(r).iloc[0]
    assert e["peak"] == pd.Timestamp("2020-12-31") and not e["recovered"]


def test_benchmark_relative_metrics_against_itself():
    rng = np.random.default_rng(0)
    r = pd.Series(rng.normal(0.01, 0.03, 36), index=pd.date_range("2021-01-31", periods=36, freq="ME"))
    m = compute_metrics(r, 0.001, benchmark=r)
    assert m["Beta"] == pytest.approx(1) and m["Tracking Error"] == pytest.approx(0)
    assert m["Upside Capture"] == pytest.approx(1) and m["Downside Capture"] == pytest.approx(1)


def test_available_window_skips_gap():
    r = pd.DataFrame({"a": [0.0, np.nan, 0.0, 0.0], "b": [0.0] * 4}, index=IDX)
    start, end = available_window(r, pd.Series({"a": 0.5, "b": 0.5}))
    assert start == IDX[2] and end == IDX[3]


def test_growth_index_and_calendar():
    r = pd.Series([0.1, 0.1], index=pd.DatetimeIndex(["2021-12-31", "2022-01-31"]))
    g = growth_index(r, 100)
    assert g.iloc[0] == 100 and g.iloc[-1] == pytest.approx(121)
    assert list(calendar_year_returns(r).round(6)) == [0.1, 0.1]


def test_risk_contributions_sum_to_one():
    u = load_universe()
    w = resolve_fund_weights({"Equity": 40, "Fixed Income": 20, "Alternatives": 40},
                             {c: u.funds_in(c) for c in u.categories})
    assert risk_contributions(u.fund_returns, w).sum() == pytest.approx(1)


def test_real_data_loads_clean():
    u = load_universe()
    assert u.fund_returns.shape == (77, 11) and not u.warnings
    assert u.fund_returns.index.is_monotonic_increasing
    assert u.fund_returns.loc["2026-11-30", "Fund1"] == pytest.approx(-0.0343)
    assert u.categories == ["Equity", "Fixed Income", "Alternatives"]
