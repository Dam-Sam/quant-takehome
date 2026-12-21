## Tests

The project has **83 automated tests** (64 test functions, five of them run with several inputs) in seven files.
Run them with:

```bash
pip install -r requirements-dev.txt
pytest
```

| File | Tests | Level | What it checks |
|---|---|---|---|
| `tests/test_engine.py` | 14 | Unit, on small hand-built series plus the real data files | Data loading, weight resolution, the monthly simulation, metrics, drawdowns, missing data, risk contribution |
| `tests/test_builder.py` | 9 | Unit, pure functions | The rules behind the portfolio builder table |
| `tests/test_risk_profile.py` | 22 | Unit, pure functions | Risk questionnaire scoring and the model allocation it suggests |
| `tests/test_advisor.py` | 10 | Unit, with a fake Claude client (no network calls) | The AI portfolio builder's prompt, weight clean-up and error handling |
| `tests/test_report.py` | 5 | Unit, building real PDFs and reading their text back | The PDF report's required and optional sections and edge cases |
| `tests/test_explain.py` | 6 | Unit, on the real data and a hand-checkable series | The worked calculations shown with *Show methodology* match the metrics exactly |
| `tests/test_app.py` | 17 | End to end, using Streamlit's `AppTest` to run the real app headlessly, click buttons and switch pages | The app runs without errors and behaves correctly as the user edits portfolios and settings |

### Calculation engine — `tests/test_engine.py`
Most of these tests use tiny inputs whose answers can be worked out by hand, so they check the formula itself, not
just that some number comes out.

| Test | How | What it covers |
|---|---|---|
| `test_resolve_equal_weight_within_category` | 60 / 40 across categories with 3 and 1 funds | Category weights are split equally within a category (Equity funds get 20% each, the lone FI fund 40%) and fund weights sum to 1. |
| `test_resolve_custom_and_zero_fallback` | Custom 3:1 split in one category, all-zero split in the other | Custom relative weights are normalized within the category (37.5% / 12.5%); an all-zero split falls back to equal weighting so the category's allocation isn't lost. |
| `test_monthly_rebalance_is_weighted_average` | Two funds at 50 / 50 over four months | With monthly rebalancing the portfolio return equals the weighted average of fund returns every month. |
| `test_buy_and_hold_equals_weighted_wealth` | 30 / 70, no rebalancing | Drift is right: compounding the portfolio returns gives exactly 0.3 × fund A's growth + 0.7 × fund B's growth. |
| `test_quarterly_resets_after_march` | Feb–Apr, fund A gains 50% in February | Weights drift in March (A goes from 50% to 60%) and are reset to target after the March quarter-end. |
| `test_metrics_known_values` | A constant 1% every month for 12 months | Total return and CAGR are 1.01¹² − 1, volatility is 0 and max drawdown is 0. |
| `test_no_annualized_returns_under_a_year` | 6 months vs a benchmark, then the same 6 months twice | Under 12 months, annualized return, Calmar, excess return, information ratio and capture ratios are blank (—) while total return, volatility and Sharpe are still given; at 12 months annualized return comes back. |
| `test_drawdown_and_recovery` | +10%, −20%, 0%, +25%, +5% | One drawdown of −20%, with the correct peak, trough and recovery months (1.1 × 0.8 × 1.25 = 1.1), 1 month to trough and 2 to recover. |
| `test_unrecovered_drawdown_from_first_month` | −10% then +5% | A loss in the very first month counts as a drawdown from the starting value (peak = the month-end before the period) and is flagged as not recovered. |
| `test_benchmark_relative_metrics_against_itself` | 36 random months compared with themselves | Beta = 1, tracking error = 0, upside and downside capture = 100%. |
| `test_available_window_skips_gap` | A fund with a missing value in month 2 | Missing data is never filled: the window starts after the gap and runs to the end. |
| `test_growth_index_and_calendar` | +10% in Dec 2021 and Jan 2022, $100 start | The growth index starts at the investment and ends at $121; calendar-year returns split correctly across years. |
| `test_risk_contributions_sum_to_one` | Balanced preset on the real data | Euler risk contributions add up to 100% of portfolio variance. |
| `test_real_data_loads_clean` | The provided CSVs | 77 months × 11 funds, no data-quality warnings, dates ascending, percent converted to decimals (Fund1 Nov 2026 = −3.43% → −0.0343), categories in the expected order. |

### Portfolio builder rules — `tests/test_builder.py`
| Test | How | What it covers |
|---|---|---|
| `test_equal_split_is_whole_numbers_with_exact_total` | Splits of 100 and 20 over 3 funds, 100 over 7, and 0 funds | Even splits are whole numbers that add up exactly (34 / 33 / 33, 7 / 7 / 6); zero funds gives an empty split. |
| `test_from_categories_and_totals_round_trip` | 40 / 20 / 40 over categories of 3, 1 and 2 funds | Category targets become fund weights (14 / 13 / 13, 20, 20 / 20) and summing them back gives the same category totals. A category not given a weight gets 0. |
| `test_even_within_categories_keeps_totals` | A lopsided allocation | The *Even split* button re-spreads each category equally without changing any category total. |
| `test_apply_edits` | Edits from the table, including bad input | Cell edits are applied to the right fund and portfolio; values are clamped to 0–100; a cleared cell becomes 0; decimals round to whole numbers; unknown columns are ignored; the stored weights are not changed in place. |
| `test_total_status` (×4) | Totals of 0, 85, 110 and 100 | The status shown under each portfolio: error when empty, warning below or above 100%, OK at exactly 100%. |
| `test_to_fractions` | 30 / 10 and all-zero | Whole percentages become fractions that sum to 1; an all-zero portfolio gives no weights. |

### App behaviour — `tests/test_app.py`
Every test also fails if the app raises an exception on any run.

| Test | What it does | What it covers |
|---|---|---|
| `test_starts_with_one_scenario` | Opens the app | It lands on Performance with one Balanced portfolio (40 / 20 / 40) and five headline metrics; the last portfolio can't be deleted and *Even split* is disabled for a preset that is already even. |
| `test_add_duplicate_remove` | Adds, edits, duplicates and deletes portfolios | New portfolios start empty and *Custom*; a duplicate is an independent copy named "(copy)"; deleting cleans up all of its state; each portfolio keeps its colour; a portfolio drops out of the results as soon as its weights stop adding up to 100%. |
| `test_new_portfolio_is_empty_and_left_out_until_100` | Adds a portfolio, then fills it | An empty portfolio is flagged on the builder, listed as "not shown" on Performance and in the sidebar, and joins the results once it reaches 100%. |
| `test_max_scenarios` | Adds portfolios up to the limit | At most five portfolios: the Add button disappears and Duplicate is disabled; deleting one frees its colour for the next new portfolio. |
| `test_preset_then_off_total` | Picks the Growth preset, then clears a cell | The preset sets 60% Equity; an off-100% total shows a warning and enables *Even split*; with no complete portfolio every page shows a message instead of crashing. |
| `test_even_split_keeps_category_totals` | Tilts Equity toward Fund1, then clicks *Even split* | Equity goes back to an even split and, since that matches the Balanced preset again, the preset label returns. |
| `test_name_survives_page_switch` | Renames a portfolio and switches pages | The name sticks across pages and appears in the sidebar summary. |
| `test_options_combinations` | Benchmark_Index2 as the benchmark + buy & hold + fixed risk-free rate + 1-year period, with two portfolios | The less common settings work together and produce results for both portfolios. |
| `test_default_names` | Adds, deletes and re-adds portfolios | New portfolios are named Portfolio 1, 2, 3…, reusing the lowest free number. |
| `test_ai_builder_disabled_without_key` | Opens Portfolios with no API key set | The *Draft portfolio* button is disabled when no `ANTHROPIC_API_KEY` is configured. |
| `test_ai_proposal_can_be_added_as_portfolio` | Puts a proposal in session state and clicks *Add to portfolios* | The proposal becomes a new portfolio with its name and exact weights, and can only be added once. |
| `test_export_dialog_lists_optional_sections` | Opens the *Export PDF report* dialog | Every optional section is offered; drift is greyed out and unticked under monthly rebalancing; calendar-year returns are available and ticked. |
| `test_export_disabled_without_complete_portfolio` | Takes the only portfolio off 100% | The export button is disabled when there is nothing to report on. |
| `test_risk_profile_questionnaire_adds_portfolio` | Answers all ten questions on the Risk profile page, switches pages, adds the result, clears | No result until every question is answered; middle answers give Balanced; answers survive a page switch; *Add as portfolio* adds a 100% portfolio that matches the Balanced preset, and only once; *Clear answers* resets every question. |
| `test_methodology_tab_hidden_until_toggled` | Opens `/methodology`, then switches on the sidebar toggle and picks the benchmark in the worked calculations | The Methodology tab, the month-by-month calculation table and the worked metric calculations are hidden by default (the URL falls back to Performance); all appear once *Show methodology* is on, the tab with its four sub-tabs; the worked calculations also work for the benchmark, which has no relative metrics. |
| `test_short_period_hides_annualized_return` | Picks a custom 6-month period | The *Annualized return* KPI card shows — with no change arrow, while total return is still shown. |
| `test_starting_point_labels_are_short` | Reads the *Starting point* options | Each model allocation is shown as a short label, e.g. "Balanced · 40/20/40" (Equity / Fixed Income / Alternatives %), short enough to fit a portfolio card; *Custom* is unchanged. |

### AI portfolio builder — `tests/test_advisor.py`
A fake client stands in for the Anthropic SDK, so these tests check what is sent and how the reply is handled
without calling the API.

| Test | How | What it covers |
|---|---|---|
| `test_to_whole_percent_sums_exactly` | Equal, already-whole, negative and single weights | Model weights become whole percentages adding up to exactly 100 (34 / 33 / 33); negatives become 0. |
| `test_fund_stats_covers_every_fund` | The real data | The per-fund statistics given to the model cover all 11 funds, with positive volatility and non-positive drawdowns. |
| `test_prompt_lists_funds_and_profile_but_not_the_client_name` | A sample client profile | The prompt lists every fund and the client's details, but the client's name is never part of it. |
| `test_clean_proposal_valid_weights_pass_through` | A valid three-fund proposal | Valid weights are kept as they are, every fund appears (zeros included) and no adjustment notes are added. |
| `test_clean_proposal_drops_unknown_and_excluded_then_rescales` | An unknown fund and a fund from an excluded category | Both are dropped with a note each, and the rest is scaled back to 100%. |
| `test_clean_proposal_with_nothing_usable_raises` | Only an unknown fund | A proposal with nothing usable raises a clear error instead of producing an empty portfolio. |
| `test_propose_portfolio_sends_structured_request` | A canned reply | The request uses the configured model, structured output and server-side fallbacks, and the reply is cleaned into weights. |
| `test_propose_portfolio_bad_stop_reason` (×2) | Replies stopped by a refusal or the token limit | Both raise a friendly error instead of using a partial proposal. |
| `test_propose_portfolio_connection_error_is_friendly` | A network failure | It is shown as "Couldn't reach…" instead of a stack trace. |

### PDF report — `tests/test_report.py`
| Test | How | What it covers |
|---|---|---|
| `test_minimal_report_has_required_sections_only` | One portfolio, no optional sections | The file is a PDF with the allocations, growth chart and key statistics vs the benchmark, and none of the optional sections. |
| `test_every_optional_section_with_several_portfolios` | Four portfolios (names with special characters), quarterly rebalancing, every section, *Prepared for* and notes | Every optional section, the client name and the advisor notes appear in the PDF. |
| `test_unavailable_sections_are_skipped` | A 10-month period with monthly rebalancing | Rolling 12-month figures and drift are marked unavailable and left out; the other sections are still included. |
| `test_rejects_unknown_section_and_empty_context` | An unknown section key; no complete portfolio | Both raise a clear error. |
| `test_file_name` | With and without a client name | The file name has the date and a cleaned-up client name, e.g. `_Jane_O_Neil_`. |

### Worked calculations — `tests/test_explain.py`
| Test | How | What it covers |
|---|---|---|
| `test_worked_values_match_compute_metrics` (×3) | A real portfolio over the full period, 36 months and 6 months | Every worked result equals `compute_metrics` (to 1e-12), every row has a formula and numbers, rows follow the metrics table's order, and over the full period every metric in the table is explained. |
| `test_benchmark_itself_and_fixed_rate` | The benchmark with a constant risk-free rate | Results still match; no benchmark-relative rows are shown for the benchmark itself. |
| `test_short_period_explains_why_blank` | A 6-month period | Annualized return is blank and the row says why. |
| `test_numbers_shown_for_a_hand_checkable_case` | A constant 1% for 12 months | The numbers shown are the expected ones (1.1268 − 1, 12 ÷ 12, no drawdown). |

### Risk profile questionnaire — `tests/test_risk_profile.py`
| Test | How | What it covers |
|---|---|---|
| `test_questionnaire_shape` | The question list and model mixes | Ten questions, five per dimension, five options each; every profile's mix adds up to 100%. |
| `test_level_bounds` (×10) | Average scores on and around each boundary | Average scores map to the five profiles at the documented cut-offs (1.8 / 2.6 / 3.4 / 4.2). |
| `test_consistent_answers_give_matching_profile` (×5) | The same option for every question | Answering option *n* everywhere gives profile *n*, its model mix and weights adding up to 100%. |
| `test_lower_of_ability_and_willingness_wins` | Ability Balanced / willingness Aggressive, and the reverse | The final profile is the lower of the two, with a reason explaining which side limited it. |
| `test_short_horizon_caps_profile` | Aggressive answers but a horizon under 3 years (then 3–5 years) | The horizon caps the profile at Conservative (Moderately conservative). |
| `test_liquidity_needs_exclude_private_funds` | Regular withdrawals | Private funds get 0% and their share goes to the liquid alternatives fund; without liquidity needs they keep it. |
| `test_loss_limit_follows_answer` | Each answer to the largest-acceptable-loss question | The stated limit (5 / 10 / 15 / 25% / none) used for the check against the mix's worst decline. |
| `test_unanswered_or_invalid_answers_raise` | A missing answer and an out-of-range one | Scoring refuses incomplete or invalid answers instead of guessing. |
| `test_allocate_whole_numbers_and_orphaned_category` | Uneven splits; a category whose only fund is excluded | Weights are whole numbers adding up to exactly 100; an emptied category's share moves to the remaining funds. |

### What the tests don't cover
- Chart rendering and layout are not checked visually; the app tests only confirm that every page runs and shows
  the expected metrics, messages and widgets.
- Several metrics (Sortino, Calmar, VaR / CVaR, information ratio, rolling figures) are exercised by the app tests
  but have no hand-calculated unit test of their own.
- Missing-data handling is tested in `available_window`; the warnings for duplicate months, calendar gaps and
  unmapped funds in the loader are not tested with deliberately broken files.
