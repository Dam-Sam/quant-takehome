"""Portfolio construction and return simulation.

Two-level allocation:
  1. The advisor sets weights for each main asset category (Equity, Fixed Income, Alternatives).
  2. Each category's weight is spread across its funds, either equally (default) or with
     custom relative weights.

The resulting fund-level target weights are then simulated month by month with drift
between rebalancing dates.
"""

from __future__ import annotations

from typing import Mapping

import numpy as np
import pandas as pd

REBALANCE_OPTIONS = {
    "Monthly": "M",
    "Quarterly": "Q",
    "Annually": "A",
    "No rebalancing (buy & hold)": None,
}


def _normalise(weights: Mapping[str, float]) -> dict[str, float]:
    clean = {k: max(float(v), 0.0) for k, v in weights.items()}
    total = sum(clean.values())
    if total <= 0:
        return {k: 0.0 for k in clean}
    return {k: v / total for k, v in clean.items()}


def resolve_fund_weights(
    category_weights: Mapping[str, float],
    funds_by_category: Mapping[str, list[str]],
    within_category: Mapping[str, Mapping[str, float] | None] | None = None,
) -> pd.Series:
    """Combine category weights and within-category splits into fund weights summing to 1.

    category_weights: e.g. {"Equity": 40, "Fixed Income": 20, "Alternatives": 40}. Any scale;
        normalised to sum to 1.
    funds_by_category: category -> list of funds in that category.
    within_category: category -> {fund: relative weight} or None for equal weighting. Relative
        weights are normalised within the category. If every custom weight in a category is
        zero, the category falls back to equal weighting so its allocation is not lost.
    """
    within_category = within_category or {}
    cat_w = _normalise(category_weights)
    out: dict[str, float] = {}
    for category, funds in funds_by_category.items():
        cw = cat_w.get(category, 0.0)
        custom = within_category.get(category)
        if custom and sum(max(float(custom.get(f, 0.0)), 0.0) for f in funds) > 0:
            split = _normalise({f: custom.get(f, 0.0) for f in funds})
        else:
            split = {f: 1.0 / len(funds) for f in funds} if funds else {}
        for f, s in split.items():
            out[f] = cw * s
    return pd.Series(out, dtype=float)


def is_rebalance_month(date: pd.Timestamp, freq: str | None) -> bool:
    if freq == "M":
        return True
    if freq == "Q":
        return date.month in (3, 6, 9, 12)
    if freq == "A":
        return date.month == 12
    return False


def simulate_portfolio(
    returns: pd.DataFrame,
    target_weights: pd.Series,
    rebalance: str | None = "M",
) -> pd.DataFrame:
    """Simulate monthly portfolio returns with weight drift and periodic rebalancing.

    The portfolio starts at the target weights at the beginning of the first month. Within a
    month each holding grows by its own return; at the end of any rebalance month weights are
    reset to target. Returns a DataFrame with columns:
      - "return": portfolio return for the month (decimal)
      - one column per fund: the beginning-of-month weight used for that month
    """
    held = target_weights[target_weights > 0]
    if held.empty:
        raise ValueError("Portfolio has no positive weights.")
    held = held / held.sum()

    r = returns[held.index]
    if r.isna().any().any():
        raise ValueError("Returns contain missing values for held funds; trim the window first.")

    target = held.to_numpy()
    w = target.copy()
    port = np.empty(len(r))
    weights_hist = np.empty((len(r), len(target)))
    values = r.to_numpy()
    for i, date in enumerate(r.index):
        weights_hist[i] = w
        rp = float(w @ values[i])
        port[i] = rp
        grown = w * (1.0 + values[i])
        w = grown / grown.sum() if grown.sum() > 0 else target.copy()
        if is_rebalance_month(date, rebalance):
            w = target.copy()

    out = pd.DataFrame(weights_hist, index=r.index, columns=held.index)
    out.insert(0, "return", port)
    return out


def portfolio_returns(
    returns: pd.DataFrame, target_weights: pd.Series, rebalance: str | None = "M"
) -> pd.Series:
    """Convenience wrapper returning only the monthly return series."""
    return simulate_portfolio(returns, target_weights, rebalance)["return"].rename("Portfolio")


def available_window(
    fund_returns: pd.DataFrame, weights: pd.Series, *others: pd.Series
) -> tuple[pd.Timestamp, pd.Timestamp]:
    """Longest contiguous window ending at the last common date where every held fund and every
    other series (benchmark, risk-free) has data. Missing-data policy: never fill or impute;
    instead restrict the analysis to the period where all required inputs are observed."""
    held = [f for f, w in weights.items() if w > 0]
    frame = fund_returns[held]
    for s in others:
        frame = frame.join(s.rename(f"__{id(s)}"), how="inner")
    complete = frame.notna().all(axis=1)
    if not complete.any():
        raise ValueError("No month has data for every held fund.")
    end = complete[complete].index.max()
    # walk backwards from end while data is complete
    upto = complete.loc[:end]
    breaks = upto[~upto]
    start = upto.index.min() if breaks.empty else upto.loc[breaks.index.max():].index[1]
    return start, end


def risk_contributions(returns: pd.DataFrame, weights: pd.Series) -> pd.Series:
    """Percentage contribution of each holding to portfolio variance (Euler decomposition,
    using target weights and the sample covariance of monthly returns). Sums to 1."""
    held = weights[weights > 0]
    cov = returns[held.index].cov().to_numpy()
    w = held.to_numpy()
    port_var = float(w @ cov @ w)
    if port_var <= 0:
        return pd.Series(0.0, index=held.index)
    return pd.Series(w * (cov @ w) / port_var, index=held.index)
