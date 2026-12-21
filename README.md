# Portfolio Performance Dashboard

An interactive Streamlit dashboard for wealth advisors. Use it in a client meeting to build a proposed allocation,
show how it would have performed historically, compare it with a benchmark or an alternative scenario, and explain
the trade-offs. Results update as soon as you change a weight.

## Quick start

```bash
python3 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py                 # opens http://localhost:8501
```

Run the tests (unit tests for the calculations plus headless UI tests):

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

## Giving the panel access

| Option | How |
|---|---|
| **Hosted (recommended)** | Push this repo to GitHub, then go to [share.streamlit.io](https://share.streamlit.io) → *Create app* → pick the repo, branch `main`, main file `app.py`. Anyone with the URL can use it on their own device. |
| Same Wi-Fi / LAN | `streamlit run app.py --server.address 0.0.0.0` and share `http://<your-LAN-IP>:8501` (macOS: `ipconfig getifaddr en0`). |
| Temporary public tunnel | Run locally, then e.g. `cloudflared tunnel --url http://localhost:8501` and share the generated URL. |

Each viewer gets their own session, so panel members can change inputs independently without affecting each other.

## What the dashboard does

**Portfolio builder (Portfolios tab).** One table holds every portfolio: one row per fund (grouped by Equity /
Fixed Income / Alternatives) and one column per portfolio, so scenarios sit side by side like a model-portfolio
spreadsheet. Each cell is that fund's % of the whole portfolio. The layout still works if the fund list grows.
- Each portfolio has a card above the table: **name**, **starting point** (Balanced, Growth, Conservative, 60/40,
  All Equity, each split evenly across a category's funds), and three buttons: **even split** (keep each category's
  total, spread it evenly across its funds), **duplicate** and **remove**. The first portfolio starts as Balanced. The
  dashed **+ Add portfolio** slot adds another, up to 5, starting **empty** (all 0%).
- Type over any cell to adjust a fund; the starting point switches to *Custom*. **Category totals** below the table
  show each portfolio's Equity / Fixed Income / Alternatives mix and whether it adds up to 100%. A portfolio that
  doesn't add up to exactly 100% is **left out of all results and charts** until it does; a warning says how far off
  it is, and the results pages list it as not shown.
- **✨ AI portfolio builder** (expander under the portfolio cards). The advisor enters the client's age, occupation,
  income, investable assets, risk profile, time horizon, liquidity needs, investment knowledge, which asset types
  to use, goals and any restrictions. Claude (`claude-sonnet-5-5`, structured output) drafts a portfolio from the
  11 funds, using each fund's historical return, volatility and drawdown, and gives a reason for each holding plus
  points to discuss. The weights are checked against the fund list and rounded to whole percentages that add up to
  exactly 100. **Add to portfolios** puts it in the table as a new column to analyse and edit like any other.
  The client's name is used only to name the portfolio and is never sent to the API. To turn the builder on, set
  `ANTHROPIC_API_KEY` in the environment or in `.streamlit/secrets.toml` (Streamlit Cloud: *App settings → Secrets*).
  Prompt and clean-up logic: `portfolio/advisor.py`.
- Each portfolio keeps its own colour for as long as it exists. The first one is the baseline for every comparison.
- The sidebar shows a short summary of each portfolio's mix on every page, with a link back to the builder.

**PDF report (sidebar → Export PDF report).** Opens a dialog to build a client-ready PDF (US Letter, landscape) from
the current portfolios, period and settings. The report always includes the portfolio allocations (category mix chart
and fund weights) and the growth chart with key statistics vs the benchmark. The advisor can also tick any of the
following: the full metrics table, calendar-year returns, drawdowns & recovery, rolling 12-month return and volatility,
risk vs capital by category, the fund correlation heatmap, and weight drift. A section that doesn't apply, e.g. drift
with monthly rebalancing, is greyed out with the reason. Optional *Prepared for* and *advisor notes* fields appear on
the first page. The PDF is built only when **Download PDF** is clicked. Charts are redrawn with matplotlib in the
dashboard's colours, so no browser or Chrome is needed on the server. Code: `dashboard/report.py` (layout and
sections) and `dashboard/export.py` (dialog).

**Sidebar settings:** benchmark (Index1, Index2, or a custom blend), rebalancing frequency (monthly / quarterly /
annual / buy & hold), risk-free rate, illustrative investment amount, and analysis period (1Y / 3Y / 5Y / Max / custom
month range).

**Pages.** These are tabs in the top bar, and each one swaps the whole page. Each has its own URL, e.g. `/risk`. Portfolios and
settings are shared by every page.

| Page | Answers |
|---|---|
| 📈 Performance | Growth of $X chart, KPI cards vs benchmark, full metrics table with a Δ column for each scenario vs the first, calendar-year returns, CSV export |
| 📉 Drawdowns & recovery | "What's the worst period and how long did it take to recover?" Underwater chart with the worst episode shaded, plus a table of every decline with months down / months to recover |
| 🛡️ Risk | Rolling 12/24/36-month return and volatility, **risk contribution vs capital by category**, fund correlation heatmap, smoothed-data caveat |
| 🧩 Allocation & funds | Category weights per scenario, fund weights alongside each fund's stand-alone stats, weight drift between rebalances |
| 🪪 Risk profile | Ten-question questionnaire (ability vs willingness to take risk) → one of five profiles, its suggested allocation, how it did vs the loss the client said they could accept, all five profiles compared, and **Add as portfolio** |
| 📘 Methodology | Four tabs: **Assumptions**, **Calculations** (every formula), **Tests** (what each test covers) and **Asset types** (plain-language definitions with examples), rendered from [`docs/methodology/`](docs/methodology/) |

Example meeting flow, mapped to the assignment:
1. *"40% Equities, 40% Alternatives, 20% Fixed Income: how has it done?"* The first scenario defaults to exactly this; pick the period.
2. *"Compared to a benchmark?"* KPI deltas and the dashed benchmark line.
3. *"What if we shifted more into Equities?"* Click **Duplicate** on it and raise Equity in the copy.
4. *"Worst period and recovery?"* Drawdowns & recovery page.
5. *"More Fixed Income — what do I give up?"* Click **+ Add scenario**, which starts as Conservative. The KPI cards and the
   metrics table's Δ column show the return given up against the change in volatility and drawdown.

## Key assumptions (details in [docs/methodology/ASSUMPTIONS.md](docs/methodology/ASSUMPTIONS.md))
- **Allocation:** each fund's % of the whole portfolio, set in the builder table (presets split each category evenly
  across its funds). Only portfolios that add up to exactly 100% are analysed. Long-only, no leverage.
- **Rebalancing:** monthly to target by default. Otherwise weights drift with returns and reset at the chosen frequency.
  No costs or taxes.
- **Returns:** CSV percentages → decimals. Portfolio return = Σ beginning-of-month weight × fund return. Returns are
  compounded geometrically.
- **Missing data:** never imputed. The analysis window is limited to months where every held fund, the benchmark and
  the risk-free series all have data (the provided files are complete). Data issues show up in the sidebar.
- **Metrics:** CAGR, volatility = monthly std × √12, Sharpe/Sortino use Benchmark_Index2 (cash-like) as the risk-free
  rate by default (switchable to a fixed rate), max drawdown measured from the growth index including the starting value.
- **Data caveat:** private-market Funds 2–4 report smoothed quarterly returns (each repeated for three months), which
  understates their volatility and drawdowns.

## Project layout
```
app.py                  Streamlit entry point: page setup, sidebar settings, calculations, top navigation
dashboard/style.py      Colours, page CSS, number formatting and chart helpers
dashboard/scenarios.py  Fund universe, model allocations, portfolio scenarios in session state
dashboard/context.py    Context: one run's settings, window, simulations and metrics, passed to each tab
dashboard/ai_builder.py AI portfolio builder panel (on the Portfolios tab)
dashboard/tabs/         One module per tab: portfolios, performance, drawdowns, risk, allocation, profile, methodology
portfolio/data.py       CSV loading, cleaning and validation
portfolio/engine.py     Allocation → fund weights, rebalancing simulation, risk contributions
portfolio/metrics.py    Performance, drawdown and rolling metrics
portfolio/risk_profile.py  Risk questionnaire: answers → profile → model allocation
portfolio/advisor.py    AI portfolio builder: client profile → Claude → cleaned fund weights
tests/                  pytest: calculation unit tests + Streamlit AppTest UI tests
docs/methodology/       Assumptions, calculations, tests and asset types (shown as tabs on the Methodology page)
data/                   Provided CSVs
```

## Branding
The UI uses a Scotiabank-style theme (`.streamlit/config.toml`): Scotia red `#EC111A` accents on white, charcoal text,
and light-grey panels. Scenarios are drawn in Scotia red, blue, yellow, violet and green, with the benchmark in dashed aqua.
This sequence was checked for colour-blind separation. The Scotia Wealth Management wordmark `assets/long_logo_wealth.svg` shows while the sidebar is open. The compact mark
`assets/logo.svg` shows when the sidebar is collapsed and is also the browser-tab icon. Either can be replaced (`.png` also works). A footer marks the app as an interview prototype,
not an official Scotiabank product.

## Tech stack
Python · Streamlit (UI and state) · pandas / NumPy (calculations) · Plotly (interactive charts) · pytest.
The calculations are pure functions kept apart from the UI, so they can be tested and reused on their own.
Portfolio returns were cross-checked against an independent vectorized calculation and match to within 1e-16.
