"""Pure helpers behind the portfolio builder table (no Streamlit), so the editing rules can be unit-tested.

A portfolio is stored as whole-number percentages of the total portfolio per fund, e.g.
{"Fund1": 10, "Fund5": 10, ...}. The builder table shows one row per fund and one column per portfolio;
category totals are derived from the fund rows.
"""

from __future__ import annotations

from typing import Mapping, Sequence

import pandas as pd


def equal_split(n: int, total: int = 100) -> list[int]:
    """n whole numbers that add up to exactly `total`, as even as possible (e.g. 3, 20 -> 7/7/6)."""
    if n <= 0:
        return []
    base, extra = divmod(int(total), n)
    return [base + (i < extra) for i in range(n)]


def from_categories(category_pcts: Mapping[str, int], funds_by_cat: Mapping[str, Sequence[str]]) -> dict[str, int]:
    """Fund percentages that give each category its share, split evenly across the category's funds."""
    out: dict[str, int] = {}
    for cat, funds in funds_by_cat.items():
        out.update(zip(funds, equal_split(len(funds), category_pcts.get(cat, 0))))
    return out


def category_totals(fund_pcts: Mapping[str, int], funds_by_cat: Mapping[str, Sequence[str]]) -> dict[str, int]:
    return {cat: sum(fund_pcts.get(f, 0) for f in funds) for cat, funds in funds_by_cat.items()}


def even_within_categories(fund_pcts: Mapping[str, int], funds_by_cat: Mapping[str, Sequence[str]]) -> dict[str, int]:
    """Keep each category's total, but spread it evenly across that category's funds."""
    return from_categories(category_totals(fund_pcts, funds_by_cat), funds_by_cat)


def apply_edits(
    weights: Mapping[str, Mapping[str, int]],
    edited_rows: Mapping[int | str, Mapping[str, object]],
    fund_order: Sequence[str],
) -> dict[str, dict[str, int]]:
    """Apply st.data_editor's `edited_rows` delta ({row position: {column: value}}) to the stored weights.

    Columns are portfolio ids; a cleared cell counts as 0 and values are clamped to 0–100.
    Returns a new {portfolio id: {fund: pct}} mapping; ids or columns that aren't portfolios are ignored.
    """
    out = {sid: dict(w) for sid, w in weights.items()}
    for row, changes in edited_rows.items():
        fund = fund_order[int(row)]
        for sid, value in changes.items():
            if sid in out:
                v = 0 if value is None or pd.isna(value) else int(round(float(value)))
                out[sid][fund] = min(max(v, 0), 100)
    return out


def total_status(total: int) -> tuple[str, str]:
    """(level, message) for a portfolio's total: level is "ok", "warning" or "error"."""
    if total == 0:
        return "error", "Empty"
    if total < 100:
        return "warning", f"{100 - total}% remaining"
    if total > 100:
        return "warning", f"Exceeds 100% by {total - 100}%"
    return "ok", "✓ 100%"


def to_fractions(fund_pcts: Mapping[str, int]) -> pd.Series:
    """Fund weights as fractions summing to 1 (totals other than 100 are scaled). All-zero -> empty Series."""
    s = pd.Series({f: max(float(v), 0.0) for f, v in fund_pcts.items()}, dtype=float)
    total = s.sum()
    return s / total if total > 0 else pd.Series(dtype=float)
