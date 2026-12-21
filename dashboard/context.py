"""Everything one run of the app has worked out (settings, analysis window, simulations, metrics).

`app.py` builds one `Context` per run and passes it to the selected tab, so every tab sees the same numbers.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from dashboard.style import mon, pct


@dataclass
class Context:
    # Portfolios
    names: dict[str, str]                          # sid -> display name (every portfolio)
    scenarios: dict[str, tuple[str, pd.Series]]   # sid -> (name, fund weights) for complete portfolios
    colors: dict[str, str]                         # sid or "BM" -> colour
    # Settings
    bm_name: str
    rf_label: str
    reb_label: str
    rebalance: str
    initial: float
    # Analysis window
    window: pd.DataFrame   # fund monthly returns over the selected period
    bm: pd.Series
    rf: pd.Series
    # Results
    series: dict[str, pd.Series]        # display name -> monthly returns (portfolios, then the benchmark)
    sims: dict[str, pd.DataFrame]       # portfolio name -> simulation (weights + return)
    keys: dict[str, str]                # display name -> colour key (sid or "BM")
    metrics: dict[str, dict[str, float]]
    episodes: dict[str, pd.DataFrame]   # display name -> drawdown episodes, deepest first
    # Display
    show_methodology: bool = False      # sidebar toggle: Methodology tab and the month-by-month calculation table

    @property
    def n_months(self) -> int:
        return len(self.window)

    @property
    def port_names(self) -> list[str]:
        return [n for n in self.series if n != self.bm_name]

    def color_of(self, name: str) -> str:
        return self.colors[self.keys[name]]

    def weights_of(self, name: str) -> pd.Series:
        return self.scenarios[self.keys[name]][1]

    def line_style(self, name: str) -> dict:
        return dict(color=self.color_of(name), width=2, dash="dash" if name == self.bm_name else "solid")

    def worst_dd_sentence(self, name: str) -> str:
        eps = self.episodes[name]
        if eps.empty:
            return f"**{name}** never fell below a previous high in this period."
        e = eps.iloc[0]
        s = (f"**{name}**'s worst decline was **{pct(e['depth'])}**, from the {mon(e['peak'])} high to the "
             f"{mon(e['trough'])} low ({int(e['months_to_trough'])} months down). ")
        if e["recovered"]:
            s += (f"It took **{int(e['months_to_recover'])} months** to get back to the previous high "
                  f"(by {mon(e['recovery'])}), so **{int(e['total_months'])} months** from high to full recovery.")
        else:
            s += f"As of {mon(self.window.index[-1])} it had **not yet recovered** its previous high."
        return s
