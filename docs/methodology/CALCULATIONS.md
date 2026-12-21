## Calculations

Each formula lists where it is computed in the code, as `file:line` (paths relative to the repo root).

### Notation
| Symbol | Meaning |
|---|---|
| $r_t$ | portfolio (or fund / benchmark) return in month $t$, as a decimal |
| $r_{i,t}$ | return of fund $i$ in month $t$ |
| $w_{i,t}$ | weight of fund $i$ at the **beginning** of month $t$ |
| $w_i^{*}$ | target weight of fund $i$ (its % in the builder ÷ 100) — `portfolio/builder.py:71-75` |
| $b_t$ | benchmark return in month $t$ |
| $rf_t$ | risk-free return in month $t$ |
| $n$ | number of months in the selected period |
| $\bar{x}$, $s(x)$ | mean and sample standard deviation (divisor $n-1$) of $x$ |

### Monthly portfolio return
Simulated in `simulate_portfolio`, `portfolio/engine.py:74-112`.

1. **Start at target.** In the first month of the period, $w_{i,1} = w_i^{*}$. — `portfolio/engine.py:96-97`
2. **Portfolio return** for the month is the beginning-of-month weighted average of fund returns
   — `portfolio/engine.py:103`:

   $$r_t = \sum_i w_{i,t}\, r_{i,t}$$

3. **Drift.** At month-end each holding has grown by its own return, so the weights going into the next month are
   — `portfolio/engine.py:105-106`:

   $$w_{i,t+1} = \frac{w_{i,t}\,(1 + r_{i,t})}{1 + r_t}$$

4. **Rebalance.** If month $t$ is a rebalance month, the drifted weights are replaced with the target:
   $w_{i,t+1} = w_i^{*}$. — `portfolio/engine.py:107-108`; rebalance months in `is_rebalance_month`,
   `portfolio/engine.py:64-71`

   | Setting | Rebalance months |
   |---|---|
   | Monthly | every month (so $r_t = \sum_i w_i^{*} r_{i,t}$ every month) |
   | Quarterly | March, June, September, December |
   | Annually | December |
   | No rebalancing | never (buy & hold) |

With no rebalancing this is the same as holding each fund separately:
$\prod_t (1 + r_t) = \sum_i w_i^{*} \prod_t (1 + r_{i,t})$.

**Benchmark blend** (monthly rebalanced): $b_t = \alpha\, b^{(1)}_t + (1-\alpha)\, b^{(2)}_t$, where $\alpha$ is the
Index1 share. — `app.py:55`

**Fixed risk-free rate**: an annual rate $R$ becomes $rf_t = (1+R)^{1/12} - 1$ every month. — `app.py:72`

### Growth and drawdown
| Quantity | Formula | Code |
|---|---|---|
| Growth index | $V_0 = $ illustrative investment, $\;V_t = V_0 \prod_{k=1}^{t} (1 + r_k)$ | `portfolio/metrics.py:18-20` |
| Running peak | $P_t = \max_{0 \le k \le t} V_k$ (includes the starting value) | `portfolio/metrics.py:37` |
| Drawdown | $DD_t = V_t / P_t - 1$ | `portfolio/metrics.py:38` (chart: `:26`) |
| Max Drawdown | $\min_t DD_t$ | `portfolio/metrics.py:112` |
| Months to Trough | months from the last peak before the drawdown to its lowest point | `portfolio/metrics.py:68` (episodes found at `:44-54`) |
| Months to Recover | months from the trough to the first month where $V_t$ is back at the previous peak (blank if not recovered by the end of the period) | `portfolio/metrics.py:69` |

### Return metrics
| Metric | Formula | Code |
|---|---|---|
| Total Return | $\prod_{t=1}^{n} (1 + r_t) - 1$ | `portfolio/metrics.py:101` |
| Annualized Return (CAGR) | $(1 + \text{Total Return})^{12/n} - 1$ | `portfolio/metrics.py:102-103` |
| Calendar-year return | $\prod_{t \in \text{year}} (1 + r_t) - 1$ (partial first / last years as-is) | `portfolio/metrics.py:174` |
| Best / Worst Month | $\max_t r_t$, $\;\min_t r_t$ | `portfolio/metrics.py:125-126` |
| % Positive Months | share of months with $r_t > 0$ | `portfolio/metrics.py:127` |

### Risk metrics
| Metric | Formula | Code |
|---|---|---|
| Annualized Volatility | $s(r)\,\sqrt{12}$ | `portfolio/metrics.py:104` |
| Excess return | $e_t = r_t - rf_t$ | `portfolio/metrics.py:98-99` |
| Sharpe Ratio | $\dfrac{12\,\bar{e}}{s(e)\,\sqrt{12}}$ | `portfolio/metrics.py:105-107` |
| Downside deviation | $DD_{down} = \sqrt{\tfrac{1}{n}\sum_t \min(e_t, 0)^2}\;\sqrt{12}$ | `portfolio/metrics.py:108` |
| Sortino Ratio | $\dfrac{12\,\bar{e}}{DD_{down}}$ | `portfolio/metrics.py:109` |
| Calmar Ratio | $\dfrac{\text{CAGR}}{\lvert \text{Max Drawdown} \rvert}$ | `portfolio/metrics.py:113` |
| Monthly VaR 95% | 5th percentile of monthly returns (linear interpolation between observations) | `portfolio/metrics.py:114` |
| Monthly CVaR 95% | mean of the monthly returns at or below VaR 95% | `portfolio/metrics.py:115` |

### Benchmark-relative metrics
Computed over the months where both the portfolio and the benchmark have data (`portfolio/metrics.py:138`).

| Metric | Formula | Code |
|---|---|---|
| Excess Return vs Benchmark | $\text{CAGR}_p - \text{CAGR}_b$ | `portfolio/metrics.py:144-146, 150` |
| Beta | $\dfrac{\operatorname{cov}(r, b)}{\operatorname{var}(b)}$ | `portfolio/metrics.py:140-141` |
| Correlation | $\dfrac{\operatorname{cov}(r, b)}{s(r)\, s(b)}$ | `portfolio/metrics.py:152` |
| Tracking Error | $s(r - b)\,\sqrt{12}$ | `portfolio/metrics.py:142-143` |
| Information Ratio | $\dfrac{\text{CAGR}_p - \text{CAGR}_b}{\text{Tracking Error}}$ | `portfolio/metrics.py:154` |
| Upside Capture | $\dfrac{\left(\prod_{b_t > 0} (1 + r_t)\right)^{12/n_{up}} - 1}{\left(\prod_{b_t > 0} (1 + b_t)\right)^{12/n_{up}} - 1}$, over the $n_{up}$ months where the benchmark rose | `portfolio/metrics.py:147, 155` → `_capture`, `:167-169` |
| Downside Capture | same formula over the $n_{down}$ months where $b_t < 0$. Below 100% means the portfolio lost less than the benchmark in down months. | `portfolio/metrics.py:147, 156` → `_capture`, `:167-169` |

### Rolling and allocation metrics
| Metric | Formula | Code |
|---|---|---|
| Rolling return ($m$ = 12 / 24 / 36 months) | $\prod_{k=t-m+1}^{t} (1 + r_k) - 1$, annualized as $(\cdot)^{12/m} - 1$ when $m > 12$ | `portfolio/metrics.py:179-180` |
| Rolling volatility | $s(r_{t-m+1}, \dots, r_t)\,\sqrt{12}$ | `portfolio/metrics.py:184` |
| Risk contribution of fund $i$ | $RC_i = \dfrac{w_i^{*}\,(\Sigma w^{*})_i}{w^{*\top} \Sigma\, w^{*}}$, where $\Sigma$ is the sample covariance of monthly fund returns over the period. $\sum_i RC_i = 1$; category figures are the sum over the category's funds. | `portfolio/engine.py:147-152`; by category `dashboard/tabs/risk.py:50` |
| Drifted category weight | $\sum_{i \in \text{category}} w_{i,t}$, the beginning-of-month weights from the simulation above | weights recorded `portfolio/engine.py:102`; by category `dashboard/tabs/allocation.py:49` |
