"""Worked calculations: each metric's formula with the actual numbers from one return series plugged in.

Shown on the Performance page when "Show methodology" is on. Every result here is worked out again from the
intermediate values it displays, and the tests check it matches `compute_metrics`, so what the page explains is
what the dashboard actually calculates.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from portfolio.metrics import (
    MIN_MONTHS_TO_ANNUALIZE,
    PERIODS_PER_YEAR,
    _align,
    drawdown_episodes,
    growth_index,
)

SQRT12 = math.sqrt(PERIODS_PER_YEAR)


def _p(x: float, d: int = 2) -> str:
    return "—" if x is None or pd.isna(x) else f"{x * 100:.{d}f}%"


def _m(d: pd.Timestamp) -> str:
    return d.strftime("%b %Y")


def _cagr(r: pd.Series) -> tuple[float, float]:
    """(compounded growth factor, annualized return) of a monthly series."""
    g = float((1 + r).prod())
    return g, g ** (PERIODS_PER_YEAR / len(r)) - 1


def worked_metrics(returns: pd.Series, risk_free: pd.Series | float = 0.0,
                   benchmark: pd.Series | None = None) -> list[dict]:
    """One row per metric: {"metric", "formula", "calculation", "value"}, in the dashboard's metric order.

    Arguments are the same as `compute_metrics`. `value` is a float (NaN where the metric isn't defined).
    """
    r = returns.dropna()
    n = len(r)
    if n == 0:
        return []
    rf = pd.Series(risk_free, index=r.index) if np.isscalar(risk_free) else risk_free.reindex(r.index)
    rows: list[dict] = []

    def add(metric: str, formula: str, calculation: str, value: float) -> None:
        rows.append({"metric": metric, "formula": formula, "calculation": calculation, "value": float(value)})

    short = n < MIN_MONTHS_TO_ANNUALIZE
    not_ann = f"Not annualized: the period has {n} months, fewer than {MIN_MONTHS_TO_ANNUALIZE}."

    # Returns -------------------------------------------------------------------------
    growth, ann = _cagr(r)
    total = growth - 1
    add("Total Return", "∏ (1 + rₜ) − 1, compounding every monthly return rₜ",
        f"{growth:.4f} − 1  (n = {n} months, {_m(r.index[0])} – {_m(r.index[-1])})", total)
    add("Annualized Return", "(1 + Total Return)^(12 / n) − 1",
        not_ann if short else f"(1 + {_p(total)})^(12 / {n}) − 1 = {1 + total:.4f}^{12 / n:.4f} − 1",
        np.nan if short else ann)

    std = float(r.std(ddof=1)) if n > 1 else np.nan
    vol = std * SQRT12
    add("Annualized Volatility", "s(rₜ) × √12, where s is the sample standard deviation (divides by n − 1)",
        f"{_p(std, 3)} × {SQRT12:.4f}", vol)

    excess = r - rf
    mean_ex = float(excess.mean())
    std_ex = float(excess.std(ddof=1)) if n > 1 else np.nan
    ann_ex, ex_vol = mean_ex * PERIODS_PER_YEAR, std_ex * SQRT12
    sharpe = ann_ex / ex_vol if ex_vol and ex_vol > 0 else np.nan
    add("Sharpe Ratio", "(mean(rₜ − rfₜ) × 12) ÷ (s(rₜ − rfₜ) × √12), with rfₜ the monthly risk-free rate",
        f"({_p(mean_ex, 3)} × 12) ÷ ({_p(std_ex, 3)} × {SQRT12:.4f}) = {_p(ann_ex)} ÷ {_p(ex_vol)}", sharpe)

    down_sq = float((np.minimum(excess, 0) ** 2).mean())
    downside = math.sqrt(down_sq) * SQRT12
    sortino = ann_ex / downside if downside > 0 else np.nan
    k_down = int((excess < 0).sum())
    add("Sortino Ratio", "(mean(rₜ − rfₜ) × 12) ÷ downside deviation, where downside deviation = "
                         "√(mean of min(rₜ − rfₜ, 0)²) × √12 over all n months",
        f"{_p(ann_ex)} ÷ (√{down_sq:.3e} × {SQRT12:.4f}) = {_p(ann_ex)} ÷ {_p(downside)}  "
        f"({k_down} of {n} months below the risk-free rate)", sortino)

    # Drawdowns -----------------------------------------------------------------------
    eps = drawdown_episodes(r)
    wealth = growth_index(r)
    if len(eps):
        e = eps.iloc[0]
        peak_v, trough_v = float(wealth.loc[e["peak"]]), float(wealth.loc[e["trough"]])
        max_dd = trough_v / peak_v - 1
        add("Max Drawdown", "min over t of (Vₜ ÷ highest V so far − 1), where V is the value of $1 invested, "
                            "starting value included",
            f"{trough_v:.4f} ÷ {peak_v:.4f} − 1  (high {_m(e['peak'])}, low {_m(e['trough'])})", max_dd)
        add("Max DD Months to Trough", "months from the high before the largest drawdown to its lowest point",
            f"{_m(e['peak'])} → {_m(e['trough'])}", e["months_to_trough"])
        if e["recovered"]:
            add("Max DD Months to Recover", "months from the lowest point until V is back at the previous high",
                f"{_m(e['trough'])} → {_m(e['recovery'])}", e["months_to_recover"])
        else:
            add("Max DD Months to Recover", "months from the lowest point until V is back at the previous high",
                f"Not recovered by {_m(r.index[-1])}", np.nan)
    else:
        max_dd = 0.0
        add("Max Drawdown", "min over t of (Vₜ ÷ highest V so far − 1)", "Never fell below a previous high", 0.0)
    calmar = ann / abs(max_dd) if max_dd < 0 and not short else np.nan
    add("Calmar Ratio", "Annualized Return ÷ |Max Drawdown|",
        not_ann if short else (f"{_p(ann)} ÷ {_p(abs(max_dd))}" if max_dd < 0 else "No drawdown in the period"),
        calmar)

    # Monthly distribution ---------------------------------------------------------------
    add("Best Month", "max rₜ", f"{_m(r.idxmax())}", r.max())
    add("Worst Month", "min rₜ", f"{_m(r.idxmin())}", r.min())
    k_pos = int((r > 0).sum())
    add("% Positive Months", "months with rₜ > 0 ÷ n", f"{k_pos} ÷ {n}", k_pos / n)

    srt = np.sort(r.values)
    pos = 0.05 * (n - 1)
    lo, hi = int(math.floor(pos)), int(math.ceil(pos))
    var95 = float(srt[lo] + (pos - lo) * (srt[hi] - srt[lo]))
    add("Monthly VaR 95%", "5th percentile of the monthly returns (linear interpolation between sorted values)",
        f"position 0.05 × (n − 1) = {pos:.2f} in the sorted returns: {_p(srt[lo])} + {pos - lo:.2f} × "
        f"({_p(srt[hi])} − ({_p(srt[lo])}))", var95)
    tail = r[r <= var95]
    add("Monthly CVaR 95%", "average of the months at or below the VaR",
        f"mean of {len(tail)} month(s): " + ", ".join(_p(v) for v in tail.sort_values()), tail.mean())

    # Relative to the benchmark ---------------------------------------------------------
    if benchmark is not None:
        rp, rb = _align(r, benchmark)
        if len(rp) > 1:
            m = len(rp)
            _, p_ann = _cagr(rp)
            _, b_ann = _cagr(rb)
            add("Excess Return vs Benchmark (ann.)", "Annualized Return − benchmark's Annualized Return",
                not_ann if short else f"{_p(p_ann)} − {_p(b_ann)}", np.nan if short else p_ann - b_ann)
            cov, var_b = float(rp.cov(rb)), float(rb.var(ddof=1))
            add("Beta", "cov(rₜ, bₜ) ÷ var(bₜ), on monthly returns (bₜ = benchmark)",
                f"{cov:.3e} ÷ {var_b:.3e}", cov / var_b if var_b > 0 else np.nan)
            sp, sb = float(rp.std(ddof=1)), float(rb.std(ddof=1))
            add("Correlation", "cov(rₜ, bₜ) ÷ (s(rₜ) × s(bₜ))",
                f"{cov:.3e} ÷ ({_p(sp, 3)} × {_p(sb, 3)})", cov / (sp * sb) if sp > 0 and sb > 0 else np.nan)
            s_act = float((rp - rb).std(ddof=1))
            te = s_act * SQRT12
            add("Tracking Error", "s(rₜ − bₜ) × √12", f"{_p(s_act, 3)} × {SQRT12:.4f}", te)
            add("Information Ratio", "Excess Return vs Benchmark ÷ Tracking Error",
                not_ann if short else f"{_p(p_ann - b_ann)} ÷ {_p(te)}",
                np.nan if short or te <= 0 else (p_ann - b_ann) / te)
            for label, mask, which in (("Upside Capture", rb > 0, "rose"), ("Downside Capture", rb < 0, "fell")):
                k = int(mask.sum())
                if short or k == 0:
                    add(label, "annualized return in the benchmark's months that " + which + " ÷ the benchmark's",
                        not_ann if short else f"The benchmark never {which} in this period", np.nan)
                    continue
                _, pa = _cagr(rp[mask])
                _, ba = _cagr(rb[mask])
                add(label, f"[(∏ (1 + rₜ))^(12 / k) − 1] ÷ [(∏ (1 + bₜ))^(12 / k) − 1], over the k months the "
                           f"benchmark {which}",
                    f"{_p(pa)} ÷ {_p(ba)}  (k = {k} of {m} months)", pa / ba if ba != 0 else np.nan)
    return rows
