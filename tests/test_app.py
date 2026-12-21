from streamlit.testing.v1 import AppTest
from streamlit.util import calc_hash

GROWTH = "Growth — 60 Eq / 10 FI / 30 Alt"


def run(setup=None, page=None):
    at = AppTest.from_file("../app.py", default_timeout=60)
    at.run()
    if page:
        goto(at, page)
    if setup:
        setup(at)
        at.run()
    assert not at.exception, at.exception
    return at


def goto(at, url_path):
    """Open a top-nav page. AppTest.switch_page only takes file paths, while st.Page identifies a
    function page by the hash of its url_path, so set that hash directly."""
    at._page_hash = calc_hash(url_path)
    at.run()
    assert not at.exception, at.exception


def by_label(widgets, label):
    return next(w for w in widgets if w.label == label)


def ids(at):
    return at.session_state["scenario_ids"]


def sidebar_text(at):
    return " ".join(m.value for m in at.sidebar.markdown)


def test_starts_with_one_scenario():
    at = run()
    assert at.title[0].value == "Performance"
    assert ids(at) == ["s1"]
    assert len(at.metric) == 5
    assert "Portfolio 1" in sidebar_text(at) and "40 / 20 / 40" in sidebar_text(at)
    goto(at, "portfolios")
    assert at.title[0].value == "Portfolios"
    assert at.button(key="s1_del").disabled  # can't remove the last scenario
    assert at.button(key="s1_even").disabled  # a preset is already an even split


def test_add_duplicate_remove():
    at = run(page="portfolios")
    at.button(key="add_scenario").click().run()
    assert ids(at) == ["s1", "s2"]
    assert at.session_state["s2_preset"] == "Custom"  # added portfolios start empty
    assert set(at.session_state["s2_w"].values()) == {0}

    at.session_state["s1_w"] = {**at.session_state["s1_w"], "Fund1": 20, "Fund5": 0}  # still 100%
    at.run()
    at.button(key="s1_dup").click().run()
    assert not at.exception, at.exception
    assert ids(at) == ["s1", "s2", "s3"]
    assert at.session_state["s3_w"] == at.session_state["s1_w"]
    assert at.session_state["s3_w"] is not at.session_state["s1_w"]  # a copy, not a shared dict
    assert at.session_state["s3_name"].endswith("(copy)")

    at.button(key="s2_del").click().run()
    assert not at.exception
    assert ids(at) == ["s1", "s3"]
    assert all(k not in at.session_state for k in ("s2_name", "s2_w", "s2_slot", "w_s2_name", "w_s2_preset"))
    # colour follows the scenario: s3 keeps its own slot after s2 is removed
    assert at.session_state["s3_slot"] == 2

    goto(at, "performance")
    assert len(at.metric) == 10  # s1 and its copy add up to 100%; ...
    at.session_state["s1_w"] = {**at.session_state["s1_w"], "Fund1": 30}
    at.run()
    assert len(at.metric) == 5  # ... once s1 is off 100% it drops out of the results


def test_new_portfolio_is_empty_and_left_out_until_100():
    at = run(page="portfolios")
    at.button(key="add_scenario").click().run()
    assert any("Portfolio 2" in i.value and "empty" in i.value for i in at.info)
    goto(at, "performance")
    assert len(at.metric) == 5  # only Portfolio 1
    assert any("Portfolio 2" in c.value for c in at.caption)  # listed as not shown
    assert "not in results" in sidebar_text(at)

    at.session_state["s2_w"] = {**at.session_state["s2_w"], "Fund1": 100}
    at.run()
    assert len(at.metric) == 10


def test_max_scenarios():
    at = run(page="portfolios")
    for _ in range(4):
        at.button(key="add_scenario").click().run()
    assert len(ids(at)) == 5 and not at.exception
    assert not any(b.key == "add_scenario" for b in at.button)  # no free slot left for the Add button
    assert at.button(key="s1_dup").disabled
    at.button(key="s1_del").click().run()
    at.button(key="add_scenario").click().run()
    assert at.session_state[f"{ids(at)[-1]}_slot"] == 0  # freed red slot is reused


def test_preset_then_off_total():
    at = run(lambda at: at.selectbox(key="w_s1_preset").set_value(GROWTH), page="portfolios")
    assert at.session_state["s1_preset"] == GROWTH
    assert sum(v for f, v in at.session_state["s1_w"].items() if f in ("Fund1", "Fund5", "Fund6", "Fund8")) == 60

    at.session_state["s1_w"] = {**at.session_state["s1_w"], "Fund1": 0}  # as if a cell were cleared
    at.run()
    assert not at.exception
    assert any("remaining" in w.value and "left out of the results" in w.value for w in at.warning)
    assert not at.button(key="s1_even").disabled

    goto(at, "performance")  # the only portfolio is incomplete: no results, no crash
    assert len(at.metric) == 0
    assert any("No portfolio adds up to 100%" in i.value for i in at.info)
    at.toggle(key="show_methodology").set_value(True).run()
    for page in ("drawdowns", "risk", "allocation", "methodology"):
        goto(at, page)


def test_even_split_keeps_category_totals():
    at = run(page="portfolios")
    w = {**at.session_state["s1_w"], "Fund1": 25, "Fund5": 5, "Fund6": 5, "Fund8": 5}  # Equity still 40
    at.session_state["s1_w"] = w
    at.run()
    at.button(key="s1_even").click().run()
    assert not at.exception
    assert at.session_state["s1_w"]["Fund1"] == 10
    assert at.session_state["s1_preset"].startswith("Balanced")  # even split of 40/20/40 is the preset again


def test_name_survives_page_switch():
    at = run(page="portfolios")
    at.text_input(key="w_s1_name").input("Core").run()
    goto(at, "performance")
    goto(at, "portfolios")
    assert at.text_input(key="w_s1_name").value == "Core"
    goto(at, "performance")
    assert "Core" in sidebar_text(at)


def test_options_combinations():
    def setup(at):
        by_label(at.selectbox, "Benchmark").set_value("Benchmark_Index2")
        by_label(at.selectbox, "Rebalancing").set_value("No rebalancing (buy & hold)")
        by_label(at.radio, "Risk-free rate (for Sharpe/Sortino)").set_value("Fixed annual rate")
        by_label(at.radio, "Period").set_value("1Y")
    at = run(setup)
    goto(at, "portfolios")
    at.button(key="s1_dup").click().run()
    goto(at, "performance")
    assert not at.exception and len(at.metric) == 10


def test_default_names():
    at = run(page="portfolios")
    at.button(key="add_scenario").click().run()
    at.button(key="add_scenario").click().run()
    names = [at.session_state[f"{i}_name"] for i in ids(at)]
    assert names == ["Portfolio 1", "Portfolio 2", "Portfolio 3"]
    at.button(key=f"{ids(at)[1]}_del").click().run()
    at.button(key="add_scenario").click().run()
    assert at.session_state[f"{ids(at)[-1]}_name"] == "Portfolio 2"  # lowest free number is reused


def test_ai_builder_disabled_without_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    at = AppTest.from_file("../app.py", default_timeout=60)
    at.secrets["ANTHROPIC_API_KEY"] = ""  # ignore a developer's local .streamlit/secrets.toml
    at.run()
    goto(at, "portfolios")
    assert at.button(key="FormSubmitter:ai_form-Draft portfolio").disabled


def test_ai_proposal_can_be_added_as_portfolio():
    from portfolio.advisor import Proposal

    weights = {f: 0 for f in at_funds()} | {"Fund1": 50, "Fund7": 30, "Fund11": 20}
    prop = Proposal(name="Steady Growth", risk_level="Balanced", summary="s", weights=weights,
                    rationale={"Fund1": "r"}, considerations=["c"], notes=[])
    at = run(page="portfolios")
    at.session_state["ai_proposal"] = prop
    at.run()
    at.button(key="ai_add").click().run()
    assert not at.exception, at.exception
    sid = ids(at)[-1]
    assert len(ids(at)) == 2 and at.session_state[f"{sid}_name"] == "Steady Growth"
    assert at.session_state[f"{sid}_w"] == weights
    assert at.button(key="ai_add").disabled  # added once


def at_funds():
    from portfolio.data import load_universe
    return list(load_universe().mapping["fund"])


def test_export_dialog_lists_optional_sections():
    at = run()
    at.button(key="report_open").click().run()
    assert not at.exception, at.exception
    boxes = {c.key: c for c in at.checkbox}
    assert {"report_metrics", "report_calendar", "report_drawdowns", "report_rolling", "report_risk",
            "report_correlation", "report_drift"} <= set(boxes)
    assert boxes["report_drift"].disabled and not boxes["report_drift"].value  # monthly rebalancing: no drift
    assert not boxes["report_calendar"].disabled and boxes["report_calendar"].value


def test_export_disabled_without_complete_portfolio():
    def setup(at):
        at.session_state["s1_w"] = {**at.session_state["s1_w"], "Fund1": 0}  # 90%, not complete
    at = run(setup)
    assert at.button(key="report_open").disabled


def test_risk_profile_questionnaire_adds_portfolio():
    from portfolio.risk_profile import QUESTIONS

    at = run(page="risk-profile")
    assert at.title[0].value == "Risk profile"
    assert len([r for r in at.radio if (r.key or "").startswith("w_rp_")]) == len(QUESTIONS)
    assert "Answer every question" in at.info[0].value
    for q in QUESTIONS:
        at.radio(key=f"w_rp_{q.key}").set_value(q.options[2])  # middle answer everywhere -> Balanced
    at.run()
    assert not at.exception, at.exception
    assert at.subheader[0].value == "Risk profile: Balanced"

    goto(at, "performance")  # answers survive a page switch
    goto(at, "risk-profile")
    assert at.subheader[0].value == "Risk profile: Balanced"

    at.button(key="rp_add").click().run()
    assert not at.exception, at.exception
    sid = ids(at)[-1]
    assert len(ids(at)) == 2 and at.session_state[f"{sid}_name"] == "Balanced (risk profile)"
    assert sum(at.session_state[f"{sid}_w"].values()) == 100
    assert at.session_state[f"{sid}_preset"].startswith("Balanced")  # same mix as the builder preset
    assert at.button(key="rp_add").disabled  # added once

    at.button(key="rp_reset").click().run()
    assert all(at.radio(key=f"w_rp_{q.key}").value is None for q in QUESTIONS)


def test_methodology_tab_hidden_until_toggled():
    def calc_table_shown(at):
        text = " ".join(m.value for m in at.markdown)
        return "Month-by-month calculation" in text and "How each metric is calculated" in text

    at = run(page="methodology")  # hidden by default: the URL falls back to the default page
    assert at.title[0].value == "Performance"
    assert not at.toggle(key="show_methodology").value
    assert not calc_table_shown(at)
    at.toggle(key="show_methodology").set_value(True).run()
    assert calc_table_shown(at)
    at.selectbox(key="worked_sel").set_value("Benchmark_Index1").run()  # the benchmark has no relative metrics
    assert not at.exception, at.exception
    goto(at, "methodology")
    assert at.title[0].value == "Methodology"
    assert len(at.tabs) == 4


def test_short_period_hides_annualized_return():
    def setup(at):
        by_label(at.radio, "Period").set_value("Custom")
    at = run(setup)
    from portfolio.data import load_universe
    months = load_universe().fund_returns.index
    at.select_slider[0].set_value((months[-6], months[-1])).run()
    assert not at.exception, at.exception
    ann = by_label(at.metric, "Annualized return")
    assert ann.value == "—" and not ann.proto.delta  # no arrow without a number
    assert by_label(at.metric, "Total return").value != "—"


def test_starting_point_labels_are_short():
    from dashboard.scenarios import CUSTOM, PRESETS
    from dashboard.tabs.portfolios import preset_label

    labels = [preset_label(p) for p in PRESETS]
    assert labels[0] == "Balanced · 40/20/40"  # Equity / Fixed Income / Alternatives %
    assert all(len(lbl) <= 24 for lbl in labels)  # fits a ~250px portfolio card
    assert preset_label(CUSTOM) == CUSTOM
    at = run(page="portfolios")
    assert at.selectbox(key="w_s1_preset").options[0] == "Balanced · 40/20/40"
