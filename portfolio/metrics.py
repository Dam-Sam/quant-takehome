"""Performance and risk metrics on monthly decimal return series."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

PERIODS_PER_YEAR = 12
# Returns are not annualized over periods shorter than a year (as in the GIPS standards): scaling up a few months'
# return would present an extrapolation as a result. Those metrics are NaN (shown as "—") below this many months.
MIN_MONTHS_TO_ANNUALIZE = PERIODS_PER_YEAR
ANNUALIZED_RETURN_METRICS = ("Annualized Return", "Calmar Ratio", "Excess Return vs Benchmark (ann.)",
                             "Information Ratio", "Upside Capture", "Downside Capture")


def growth_index(returns: pd.Series, start_value: float = 1.0) -> pd.Series:
    """Value of `start_value` invested at the start of the first month.

    Includes a starting point dated at the prior month-end so charts begin at start_value.
    """
    start_date = returns.index[0] - pd.offsets.MonthEnd(1)
    values = start_value * (1.0 + returns).cumprod()
    return pd.concat([pd.Series([start_value], index=[start_date]), values]).rename(returns.name)


def drawdown_series(returns: pd.Series) -> pd.Series:
    """Percentage decline from the running peak of the growth index (0 at new highs)."""
    wealth = growth_index(returns)
    return (wealth / wealth.cummax() - 1.0).rename(returns.name)


def drawdown_episodes(returns: pd.Series, min_depth: float = 0.0) -> pd.DataFrame:
    """Every peak -> trough -> recovery episode, deepest first.

    Columns: peak, trough, recovery (NaT if not recovered by the end of the window), depth
    (negative decimal), months_to_trough, months_to_recover (trough -> recovery, NaN if not
    recovered), total_months (peak -> recovery, or peak -> window end if not recovered).
    """
    wealth = growth_index(returns)
    peak_val = wealth.cummax()
    dd = wealth / peak_val - 1.0
    dates = list(wealth.index)

    episodes = []
    in_dd = False
    peak_i = trough_i = 0
    for i in range(len(dd)):
        if dd.iloc[i] < 0:
            if not in_dd:
                in_dd, peak_i, trough_i = True, i - 1, i
            elif dd.iloc[i] < dd.iloc[trough_i]:
                trough_i = i
        elif in_dd:
            episodes.append((peak_i, trough_i, i))
            in_dd = False
    if in_dd:
        episodes.append((peak_i, trough_i, None))

    rows = []
    last_i = len(dates) - 1
    for p, t, rec in episodes:
        depth = float(dd.iloc[t])
        if depth > -abs(min_depth):
            continue
        rows.append(
            {
                "peak": dates[p],
                "trough": dates[t],
                "recovery": dates[rec] if rec is not None else pd.NaT,
                "depth": depth,
                "months_to_trough": t - p,
                "months_to_recover": (rec - t) if rec is not None else np.nan,
                "total_months": (rec if rec is not None else last_i) - p,
                "recovered": rec is not None,
            }
        )
    cols = ["peak", "trough", "recovery", "depth", "months_to_trough",
            "months_to_recover", "total_months", "recovered"]
    return pd.DataFrame(rows, columns=cols).sort_values("depth").reset_index(drop=True)


def _align(*series: pd.Series) -> list[pd.Series]:
    df = pd.concat(series, axis=1, join="inner").dropna()
    return [df.iloc[:, i] for i in range(df.shape[1])]


def compute_metrics(
    returns: pd.Series,
    risk_free: pd.Series | float = 0.0,
    benchmark: pd.Series | None = None,
) -> dict[str, float]:
    """Headline and risk metrics for one monthly return series.

    risk_free: monthly decimal risk-free series aligned to `returns`, or a constant monthly rate.
    benchmark: optional monthly benchmark returns for relative metrics.
    """
    r = returns.dropna()
    n = len(r)
    if n == 0:
        return {}
    rf = pd.Series(risk_free, index=r.index) if np.isscalar(risk_free) else risk_free.reindex(r.index)
    excess = r - rf

    total = float((1 + r).prod() - 1)
    years = n / PERIODS_PER_YEAR
    ann_return = (1 + total) ** (1 / years) - 1 if total > -1 else -1.0
    vol = float(r.std(ddof=1) * math.sqrt(PERIODS_PER_YEAR)) if n > 1 else np.nan
    ann_excess = float(excess.mean() * PERIODS_PER_YEAR)
    ex_vol = float(excess.std(ddof=1) * math.sqrt(PERIODS_PER_YEAR)) if n > 1 else np.nan
    sharpe = ann_excess / ex_vol if ex_vol and ex_vol > 0 else np.nan
    downside = float(np.sqrt((np.minimum(excess, 0) ** 2).mean()) * math.sqrt(PERIODS_PER_YEAR))
    sortino = ann_excess / downside if downside > 0 else np.nan

    eps = drawdown_episodes(r)
    max_dd = float(eps["depth"].min()) if len(eps) else 0.0
    calmar = ann_return / abs(max_dd) if max_dd < 0 else np.nan
    var95 = float(np.percentile(r, 5))
    cvar95 = float(r[r <= var95].mean())

    m: dict[str, float] = {
        "Total Return": total,
        "Annualized Return": ann_return,
        "Annualized Volatility": vol,
        "Sharpe Ratio": sharpe,
        "Sortino Ratio": sortino,
        "Max Drawdown": max_dd,
        "Calmar Ratio": calmar,
        "Best Month": float(r.max()),
        "Worst Month": float(r.min()),
        "% Positive Months": float((r > 0).mean()),
        "Monthly VaR 95%": var95,
        "Monthly CVaR 95%": cvar95,
        "Months": float(n),
    }
    if len(eps):
        worst = eps.iloc[0]
        m["Max DD Months to Trough"] = float(worst["months_to_trough"])
        m["Max DD Months to Recover"] = float(worst["months_to_recover"]) if worst["recovered"] else np.nan

    if benchmark is not None:
        rp, rb = _align(r, benchmark)
        if len(rp) > 1:
            var_b = float(rb.var(ddof=1))
            beta = float(rp.cov(rb) / var_b) if var_b > 0 else np.nan
            active = rp - rb
            te = float(active.std(ddof=1) * math.sqrt(PERIODS_PER_YEAR))
            b_total = float((1 + rb).prod() - 1)
            b_ann = (1 + b_total) ** (PERIODS_PER_YEAR / len(rb)) - 1
            p_ann = (1 + float((1 + rp).prod() - 1)) ** (PERIODS_PER_YEAR / len(rp)) - 1
            up, down = rb > 0, rb < 0
            m.update(
                {
                    "Excess Return vs Benchmark (ann.)": p_ann - b_ann,
                    "Beta": beta,
                    "Correlation": float(rp.corr(rb)),
                    "Tracking Error": te,
                    "Information Ratio": (p_ann - b_ann) / te if te > 0 else np.nan,
                    "Upside Capture": _capture(rp[up], rb[up]),
                    "Downside Capture": _capture(rp[down], rb[down]),
                }
            )
    if n < MIN_MONTHS_TO_ANNUALIZE:
        m.update({k: np.nan for k in ANNUALIZED_RETURN_METRICS if k in m})
    return m


def _capture(rp: pd.Series, rb: pd.Series) -> float:
    """Geometric capture ratio: annualised portfolio return / annualised benchmark return,
    computed over the benchmark's up (or down) months only."""
    if len(rb) == 0:
        return np.nan
    bp = (1 + rp).prod() ** (PERIODS_PER_YEAR / len(rp)) - 1
    bb = (1 + rb).prod() ** (PERIODS_PER_YEAR / len(rb)) - 1
    return float(bp / bb) if bb != 0 else np.nan


def calendar_year_returns(returns: pd.Series) -> pd.Series:
    """Compounded return per calendar year (partial years included as-is)."""
    return (1 + returns).groupby(returns.index.year).prod() - 1


def rolling_return(returns: pd.Series, window: int = 12) -> pd.Series:
    """Trailing `window`-month compounded return (annualised when window > 12)."""
    gross = (1 + returns).rolling(window).apply(np.prod, raw=True)
    return gross ** (PERIODS_PER_YEAR / window) - 1 if window > PERIODS_PER_YEAR else gross - 1


def rolling_volatility(returns: pd.Series, window: int = 12) -> pd.Series:
    return returns.rolling(window).std(ddof=1) * math.sqrt(PERIODS_PER_YEAR)
