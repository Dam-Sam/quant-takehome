"""Loading and validation of the fund universe, fund returns and benchmark returns.

All returns are converted from percent (as provided in the CSVs) to decimals
(1.25 -> 0.0125) at load time so every downstream calculation works in decimals.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

CATEGORY_ORDER = ["Equity", "Fixed Income", "Alternatives"]


@dataclass
class Universe:
    """Everything the dashboard needs about the investable universe."""

    mapping: pd.DataFrame  # columns: fund, category, asset_type (one row per fund)
    fund_returns: pd.DataFrame  # index: month-end dates (ascending), columns: funds, decimals
    benchmark_returns: pd.DataFrame  # index: month-end dates (ascending), columns: benchmarks
    warnings: list[str] = field(default_factory=list)

    @property
    def categories(self) -> list[str]:
        present = list(self.mapping["category"].unique())
        ordered = [c for c in CATEGORY_ORDER if c in present]
        return ordered + sorted(c for c in present if c not in ordered)

    def funds_in(self, category: str) -> list[str]:
        return list(self.mapping.loc[self.mapping["category"] == category, "fund"])

    def label(self, fund: str) -> str:
        """Human label, e.g. 'Fund1 · US Equity'."""
        row = self.mapping.loc[self.mapping["fund"] == fund]
        return f"{fund} · {row['asset_type'].iloc[0]}" if len(row) else fund

    @property
    def benchmarks(self) -> list[str]:
        return list(self.benchmark_returns.columns)


def _read_returns(path: Path, warnings: list[str]) -> pd.DataFrame:
    df = pd.read_csv(path)
    df.columns = [c.strip() for c in df.columns]
    df["Date"] = pd.to_datetime(df["Date"], format="%m/%d/%Y")
    # Normalise every date to its calendar month-end so files can be aligned safely.
    df["Date"] = df["Date"] + pd.offsets.MonthEnd(0)

    dupes = df["Date"].duplicated(keep="last")
    if dupes.any():
        warnings.append(f"{path.name}: {int(dupes.sum())} duplicate month(s) found; kept the last row.")
        df = df.loc[~dupes]

    df = df.set_index("Date").sort_index()
    df = df.apply(pd.to_numeric, errors="coerce") / 100.0

    n_missing = int(df.isna().sum().sum())
    if n_missing:
        warnings.append(
            f"{path.name}: {n_missing} missing or non-numeric value(s). "
            "Affected months are excluded from the analysis window for funds that hold weight."
        )

    full_range = pd.date_range(df.index.min(), df.index.max(), freq="ME")
    gaps = full_range.difference(df.index)
    if len(gaps):
        warnings.append(f"{path.name}: {len(gaps)} calendar month(s) missing from the series.")
        df = df.reindex(full_range)
    df.index.name = "Date"
    return df


def load_universe(data_dir: Path | str = DATA_DIR) -> Universe:
    data_dir = Path(data_dir)
    warnings: list[str] = []

    mapping = pd.read_csv(data_dir / "Fund_Mapping.csv")
    mapping.columns = [c.strip() for c in mapping.columns]
    mapping = mapping.rename(
        columns={"Fund Name": "fund", "Main Category": "category", "Asset Type": "asset_type"}
    )
    mapping = mapping.apply(lambda s: s.str.strip())

    funds = _read_returns(data_dir / "Funds_Monthly_Returns.csv", warnings)
    benchmarks = _read_returns(data_dir / "Benchmark_Monthly_Returns.csv", warnings)

    unmapped = [f for f in funds.columns if f not in set(mapping["fund"])]
    if unmapped:
        warnings.append(f"Funds with returns but no mapping were ignored: {', '.join(unmapped)}.")
    no_returns = [f for f in mapping["fund"] if f not in funds.columns]
    if no_returns:
        warnings.append(f"Mapped funds with no return history were ignored: {', '.join(no_returns)}.")

    mapping = mapping[mapping["fund"].isin(funds.columns)].reset_index(drop=True)
    funds = funds[list(mapping["fund"])]

    return Universe(mapping=mapping, fund_returns=funds, benchmark_returns=benchmarks, warnings=warnings)
