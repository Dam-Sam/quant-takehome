"""Plain-language explanations of every statistic, shown as hover tooltips (ⓘ) next to it.

Written for someone with no investment background: no jargon, a concrete example where it helps.
"""

from __future__ import annotations

import html

from portfolio.metrics import ANNUALIZED_RETURN_METRICS

METRIC_HELP: dict[str, str] = {
    "Total Return": "How much the investment grew over the whole period. 25% means every $100 became $125.",
    "Annualized Return": "The average growth per year, with each year's gains building on the last. If the "
                         "portfolio had grown at exactly this rate every year, it would have ended at the same "
                         "value. Lets you compare periods of different lengths.",
    "Annualized Volatility": "How bumpy the ride was: how much the value swung up and down from month to month, "
                             "expressed per year. Higher means bigger and more frequent swings, and a greater chance "
                             "of being down at the moment you need the money.",
    "Sharpe Ratio": "Reward for the bumpiness. It takes the return earned above a safe cash investment and divides "
                    "it by the volatility. Higher is better: more extra return for each bit of up-and-down. Above 1 "
                    "is generally seen as good.",
    "Sortino Ratio": "Like the Sharpe ratio, but it only counts the downward swings as risk, since few investors "
                     "mind surprises on the upside. Higher is better.",
    "Max Drawdown": "The biggest drop from a high point to a later low point. −20% means that at its worst, $100 "
                    "at the peak fell to $80 before recovering. It is the worst loss someone who invested at the "
                    "top would have seen.",
    "Max DD Months to Trough": "How many months the biggest drop lasted, from the high point down to the lowest "
                               "point.",
    "Max DD Months to Recover": "After the lowest point of the biggest drop, how many months it took to climb back "
                                "to the previous high. Blank if it had not got back there by the end of the period.",
    "Calmar Ratio": "Yearly growth divided by the size of the biggest drop. Higher means more growth for the pain "
                    "of the worst loss.",
    "Best Month": "The largest gain in any single month.",
    "Worst Month": "The largest loss in any single month.",
    "% Positive Months": "The share of months in which the portfolio went up.",
    "Monthly VaR 95%": "A line for a bad month. In 19 out of 20 months the portfolio did better than this. −3% "
                       "means a month worse than −3% happened only about once every 20 months.",
    "Monthly CVaR 95%": "How bad the bad months were: the average of the worst 1-in-20 months, the ones below the "
                        "VaR line. A sense of what a really rough month looks like.",
    "Excess Return vs Benchmark (ann.)": "How much more (or less) the portfolio earned per year than the benchmark "
                                         "it is compared with. Positive means it beat the benchmark.",
    "Beta": "How strongly the portfolio follows the benchmark's moves. 1 means it typically moves by the same "
            "amount. 0.5 means about half as much: if the benchmark falls 10%, the portfolio tends to fall about 5%. "
            "Above 1 means it swings more than the benchmark.",
    "Correlation": "How closely the portfolio moves in step with the benchmark, on a scale from −1 to 1. Near 1: "
                   "they usually rise and fall together. Near 0: no clear link. Below 0: they tend to move in "
                   "opposite directions.",
    "Tracking Error": "How differently the portfolio behaves from the benchmark, per year. Low means it closely "
                      "mirrors the benchmark; high means its results can differ a lot, in either direction.",
    "Information Ratio": "How consistently the portfolio beat the benchmark: the extra yearly return divided by how "
                         "much its path differed from the benchmark's. Higher means steady outperformance rather "
                         "than one lucky stretch.",
    "Upside Capture": "In months when the benchmark rose, how much of that gain the portfolio also got. 80% means "
                      "it gained about $0.80 for every $1 the benchmark gained. Higher is better.",
    "Downside Capture": "In months when the benchmark fell, how much of that loss the portfolio also took. 60% means "
                        "it lost about $0.60 for every $1 the benchmark lost. Lower is better.",
    "Months": "The number of months in the period analysed.",
}
for _k in ANNUALIZED_RETURN_METRICS:
    METRIC_HELP[_k] += (" Shown as — for periods under 1 year: a few months' return isn't scaled up to a "
                        "yearly figure.")

# Performance tab
DELTA_COLUMNS = ("Each Δ column shows that portfolio's figure minus the first portfolio's, so you can see at a "
                 "glance where it does better or worse.")
WORKED_CALCULATIONS = ("Every metric in the table above, with its formula and the actual numbers from the selected "
                       "period plugged in, so each result can be checked by hand. Pick a portfolio or the benchmark.")
CALCULATION_TABLE = ("A month-by-month walk-through of how the portfolio's value is worked out: how much sits in "
                     "each fund, what each fund earned or lost, and how the mix shifts as some funds grow faster "
                     "than others.")
CALC_COLUMNS: dict[str, str] = {
    "Portfolio value at start": "What the whole portfolio was worth at the start of the month.",
    "Weight at start": "The share of the portfolio held in this fund at the start of the month.",
    "Holding at start": "The dollar amount held in this fund at the start of the month.",
    "Fund return": "How much this fund went up or down during the month.",
    "Gain / loss": "The dollars this fund made or lost during the month.",
    "Holding at end": "The dollar amount in this fund at the end of the month, after its gain or loss.",
    "Portfolio value at end": "What the whole portfolio was worth at the end of the month.",
    "Weight at end": "The fund's share of the portfolio at month-end. Funds that did well become a bigger share.",
    "Rebalanced at month-end": "Whether the holdings were reset to the planned mix at the end of this month, by "
                               "selling some of what grew and buying more of what lagged.",
}
CALENDAR_YEARS = ("The return for each calendar year on its own. Shows how results varied from year to year, "
                  "including the bad years that averages hide.")

# Drawdowns tab
DRAWDOWN_COLUMNS: dict[str, str] = {
    "Peak": "The month-end of the last high point before the drop began.",
    "Trough": "The month-end where the value was at its lowest during the drop.",
    "Recovered": "The first month-end when the value was back at or above the previous high.",
    "Depth": "How far the value fell from the high point to the lowest point.",
    "Months down": "Months from the high point to the lowest point.",
    "Months to recover": "Months from the lowest point back to the previous high.",
    "Total months": "Months from the high point until fully recovered (or until the end of the period, if it "
                    "had not recovered yet).",
}

# Risk tab
ROLLING_WINDOW = ("Instead of one number for the whole period, these charts look at a moving slice of time. Each "
                  "point covers the months just before that date: the left chart shows the return someone would "
                  "have earned over that stretch (per year for 24 and 36 months), the right chart how bumpy it was. "
                  "Shows how much results depend on when you happened to invest.")
RISK_SHARE = ("Grey bars show how the money is split between asset types. Coloured bars show how much of the "
              "portfolio's ups and downs each type is responsible for. A type with a much longer coloured bar "
              "than grey bar drives most of the swings, even though it holds less of the money.")
CORRELATION = ("How closely each pair of funds moved together month to month, from −1 to 1. Blue (near 1): they "
               "tend to rise and fall together. Pale (near 0): no clear link. Red (below 0): they tend to move in "
               "opposite directions. Mixing funds that don't move together smooths out the ride.")

# Allocation tab
TARGET_ALLOCATION = "How each portfolio's money is planned to be split between stocks, bonds and alternatives."
FUND_TABLE = ("Every fund available, how much of each portfolio it makes up, and how the fund did on its own over "
              "the selected period.")
FUND_COLUMNS: dict[str, str] = {
    "Asset type": "What the fund invests in.",
    "Weight": "The share of this portfolio's money planned for this fund.",
    "Ann. return": METRIC_HELP["Annualized Return"],
    "Volatility": METRIC_HELP["Annualized Volatility"],
    "Sharpe": METRIC_HELP["Sharpe Ratio"],
    "Max drawdown": METRIC_HELP["Max Drawdown"],
}
DRIFT = ("Between resets, funds that do well grow into a bigger share of the portfolio and the rest shrink, so "
         "the mix drifts away from the plan. This shows each asset type's share at the start of every month.")


def tip(text: str) -> str:
    """HTML for a hoverable ⓘ icon showing `text`. Also opens on keyboard focus and on tap (via focus)."""
    return (f'<span class="tip" tabindex="0" role="note" aria-label="{html.escape(text, quote=True)}">i'
            f'<span class="tip-text">{html.escape(text)}</span></span>')
