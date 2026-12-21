## Assumptions

### Data
| File | Content | Handling |
|---|---|---|
| `Fund_Mapping.csv` | 11 funds → Main Category (Equity / Fixed Income / Alternatives) → Asset Type | Each asset type maps to exactly one fund, so the hierarchy is **Category → Fund (Asset Type)**. |
| `Funds_Monthly_Returns.csv` | Monthly % returns, Jul 2020 – Nov 2026 (77 months) | Percent values are converted to decimals (1.25 → 0.0125). Dates are normalized to month-end and sorted ascending. |
| `Benchmark_Monthly_Returns.csv` | Monthly % returns of Benchmark_Index1 and Benchmark_Index2, same months | Same treatment. |

**Observations about the data**
- No missing values, no duplicate months and no gaps in the provided files.
- **Funds 2, 3 and 4 (Private Equity, Private Credit, Private Infrastructure) are smoothed.** Each quarterly return
  is spread evenly over three months, so the same value repeats three months in a row. Smoothed returns understate
  volatility, correlation and drawdowns. Portfolios heavy in Alternatives therefore look less risky than they really
  are. This is common for private-market data, and the dashboard calls it out without trying to "de-smooth" it.
- **Benchmark_Index2 behaves like a cash / T-bill index** (≈0.2% per month, ≈0.16% monthly std, almost never
  negative). It is the default risk-free rate for Sharpe and Sortino, and it can still be picked as a benchmark.
  Benchmark_Index1 looks like a balanced multi-asset index.
- **Returns are total returns, net of fund fees**, all in the same currency, and each row's date labels the month
  whose return it holds (07/31/2020 and 07/01/2020 both mean July 2020).

### Allocation within asset categories
- **Equal weighting by default.** A model preset sets each category's weight (e.g. Balanced = 40 Equity / 20 Fixed
  Income / 40 Alternatives) and splits it **equally across the funds in that category**. Equal weighting is the
  neutral choice when there is no view on individual managers, and it spreads manager risk as evenly as possible.
- **Whole percentages.** Weights are stored as whole numbers of the total portfolio. When a category doesn't divide
  evenly, the leftover points go one each to the first funds in file order, so the category total is exact
  (e.g. 20% over three funds is 7 / 7 / 6; 40% over three is 14 / 13 / 13).
- **Advisor overrides.** Any fund's weight can be edited directly in the builder table, so a category can be tilted
  toward particular funds. The portfolio then shows as *Custom*. The **Even split** button spreads each category's
  current total equally across its funds again, keeping the category totals unchanged.
- **Category weights are derived**, not stored: each category's weight is the sum of its funds' weights.
- A category set to 0% holds none of its funds.

### Risk profile questionnaire
- **Two dimensions, lower one wins.** Five questions measure the client's *ability* to take risk (horizon, age,
  income security, withdrawals, share of savings) and five their *willingness* (reaction to a 20% fall, largest
  acceptable loss, goal, experience, preferred range of outcomes). Each answer scores 1–5, each dimension is the
  average, and averages map to five profiles at 1.8 / 2.6 / 3.4 / 4.2. The client's profile is the **lower** of the
  two, as is usual in suitability assessments.
- **Horizon caps.** Money needed within 3 years caps the profile at Conservative; within 3–5 years at Moderately
  conservative, because there may not be time to recover from a decline.
- **Model mixes** (Equity / Fixed Income / Alternatives): Conservative 20 / 60 / 20, Moderately conservative
  30 / 45 / 25, Balanced 40 / 20 / 40, Growth 60 / 10 / 30, Aggressive 80 / 0 / 20. Conservative, Balanced and Growth
  match the builder presets. Each category is split equally across its funds, as for the presets.
- **Liquidity.** With regular withdrawals or a horizon under 3 years, the private funds (2–4) are left out and the
  Alternatives share goes to the liquid alternatives fund (Fund 11).
- **Loss check.** The mix's worst decline over the selected period is compared with the largest fall the client said
  they could accept. In this data even the Conservative mix fell about 10% (the 2022 bond sell-off), so the page names
  the profiles that stayed within the limit, or says none did, instead of simply suggesting a lower profile.
- The questionnaire is an illustrative starting point for the conversation, not a regulatory KYC assessment.

### Portfolio construction
- **Long-only, fully invested.** Each fund weight is 0–100% of the portfolio. No leverage, no shorting and no cash
  sleeve; the weights must add up to exactly 100%.
- **Only complete portfolios are analysed.** A portfolio whose weights don't add up to 100% is left out of every
  calculation and chart (and flagged) rather than rescaled, so results never show an allocation the advisor didn't
  actually enter. New portfolios start at 0% and join the results once they reach 100%.
- **Fixed targets.** The target weights stay the same for the whole period; there are no glide paths, tactical
  shifts or target changes.
- Up to five portfolios can be compared side by side against one benchmark.

### Rebalancing
- The portfolio is invested at target weights at the start of the first month of the selected period.
- Between rebalances, weights **drift** with each fund's performance.
- **Frequency** (sidebar): *Monthly* (default; weights reset to target at every month-end), *Quarterly* (reset at
  the end of Mar / Jun / Sep / Dec), *Annually* (reset at the end of Dec), or *No rebalancing* (buy & hold).
- **Calendar rebalance dates.** Quarterly and annual resets fall on fixed calendar month-ends, so a period that
  starts mid-quarter or mid-year has a shorter first holding period.
- **Perfect, free rebalancing.** Holdings go back exactly to target with no transaction costs, taxes, bid/ask
  spreads, minimum trade sizes or market impact. There are no contributions or withdrawals.
- **Private funds are treated as liquid.** Funds 2–4 are rebalanced like public funds. In practice private
  investments have lock-ups, capital calls and redemption limits, so the chosen frequency may not be achievable.

### Calculations
- **Monthly granularity.** Returns, trades and rebalances happen only at month-end. A fall that recovers within a
  month does not show up in drawdowns, VaR or drift.
- **Same months for everything.** Portfolios, benchmark and risk-free rate are always evaluated over exactly the
  same months. Presets are the last 1 / 3 / 5 years or Max, all ending at the latest month; Custom picks any start
  and end month. The minimum period is 3 months.
- **Growth charts** start at the illustrative investment at the month-end before the first included month.
- **Risk-free rate.** By default Benchmark_Index2, month by month, assumed to be on the same basis and timing as the
  fund returns. The *Fixed annual rate* option converts one constant annual rate to a monthly rate for the whole
  period, which differs from the actual rate path.
- **Floating-point percentages.** All calculations are done in decimals; rounding happens only for display.

### Missing data
The provided files are complete, but the app handles missing data anyway:
- Values are **never filled or interpolated**. Doing so would invent returns.
- The selectable window is limited to the longest unbroken run of months, ending at the latest common month, where
  **every fund held by any portfolio**, the benchmark and the risk-free series all have data. Funds with zero weight
  don't restrict the window.
- Non-numeric values are treated as missing. Duplicate months keep the last row. Calendar months missing from a file
  are added as blank rows so they break the window rather than being silently skipped.
- Funds that appear in only one of the mapping or returns files are dropped.
- Every one of these cases is reported under "Data quality notes" in the sidebar.

### Performance metrics
- **No annualized returns for periods under a year.** With fewer than 12 months, annualized return, the Calmar
  ratio, excess return vs benchmark, the information ratio and upside / downside capture are shown as —. Scaling a
  few months' return up to a yearly figure would present an extrapolation as a result (the GIPS standards forbid it
  for the same reason); total return covers these periods. Volatility, Sharpe and Sortino are still shown, scaled to
  a year as usual, but rest on few data points.
- **Sample statistics, equal weight on every month.** Volatility, Sharpe, beta, correlation and the covariance
  matrix use every month in the period with equal weight, as if risk did not change over time. Standard deviations
  use the sample formula (n − 1).
- **√12 annualization** assumes monthly returns are independent. Smoothed private-fund returns are autocorrelated,
  so this understates their annual volatility on top of the smoothing itself.
- **Geometric vs arithmetic.** Annualized return, excess return vs benchmark, the information ratio and capture
  ratios are geometric (compounded); Sharpe and Sortino use the arithmetic mean of excess returns. This is standard,
  but the two kinds of figure are not directly comparable.
- **Drawdowns** are measured on the month-end growth index, and the starting value counts as a previous high, so
  a loss in the first month is a drawdown.
- **Risk contribution uses target weights**, not the drifted weights held between rebalances.
- **Small-sample tail risk.** Historical VaR / CVaR at 95% rests on roughly 1 month in 20 (about 4 observations over
  the full history), so these figures are noisy.
- **Relative metrics** (beta, tracking error, capture ratios…) are measured against the benchmark selected in the
  sidebar. The benchmark itself has no relative metrics.

All figures are **historical and illustrative**. They show how a fixed allocation would have behaved in the past,
not a forecast.
