"""Fund universe, model allocations, and the portfolio scenarios kept in session state.

Each scenario's state lives in plain session-state keys: {sid}_name, {sid}_preset, {sid}_slot and
{sid}_w ({fund: % of the whole portfolio}). Widgets use separate "w_{sid}_..." keys because Streamlit
drops a widget's state on runs where it isn't drawn, i.e. whenever another page is open.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from dashboard.style import BENCHMARK_COLOR, SCENARIO_COLORS
from portfolio.advisor import Proposal
from portfolio.builder import apply_edits, even_within_categories, from_categories, to_fractions
from portfolio.data import load_universe


@st.cache_data
def get_universe():
    return load_universe()


U = get_universe()
FUNDS_BY_CAT = {c: U.funds_in(c) for c in U.categories}
FUND_ORDER = [f for c in U.categories for f in FUNDS_BY_CAT[c]]  # row order of the builder table
CAT_OF = U.mapping.set_index("fund")["category"]

PRESETS: dict[str, dict[str, int]] = {
    "Balanced — 40 Eq / 20 FI / 40 Alt": {"Equity": 40, "Fixed Income": 20, "Alternatives": 40},
    "Growth — 60 Eq / 10 FI / 30 Alt": {"Equity": 60, "Fixed Income": 10, "Alternatives": 30},
    "Conservative — 20 Eq / 60 FI / 20 Alt": {"Equity": 20, "Fixed Income": 60, "Alternatives": 20},
    "Classic 60/40 — 60 Eq / 40 FI": {"Equity": 60, "Fixed Income": 40, "Alternatives": 0},
    "All Equity — 100 Eq": {"Equity": 100, "Fixed Income": 0, "Alternatives": 0},
}
CUSTOM = "Custom"
MAX_SCENARIOS = len(SCENARIO_COLORS)
DEFAULT_PRESET = "Balanced — 40 Eq / 20 FI / 40 Alt"  # the first portfolio starts here; added ones start empty
PRESET_WEIGHTS = {p: from_categories(cats, FUNDS_BY_CAT) for p, cats in PRESETS.items()}


# --------------------------------------------------------------------------------------
# Callbacks
# --------------------------------------------------------------------------------------
def _scenario_keys(sid: str) -> list[str]:
    return [k for k in st.session_state.keys()
            if isinstance(k, str) and (k.startswith(f"{sid}_") or k.startswith(f"w_{sid}_"))]


def _reset_editor() -> None:
    """Start a fresh table widget. Needed after any change made outside the table (preset, even split,
    adding or removing a portfolio): the old widget would otherwise replay its earlier cell edits on top."""
    st.session_state["editor_v"] = st.session_state.get("editor_v", 0) + 1


def _refresh_preset(sid: str) -> None:
    """Show the matching model allocation when the weights equal one, otherwise Custom."""
    w = st.session_state[f"{sid}_w"]
    st.session_state[f"{sid}_preset"] = next((p for p, pw in PRESET_WEIGHTS.items() if pw == w), CUSTOM)


def add_scenario(copy_from: str | None = None) -> None:
    """Create a scenario. Its colour slot is the first one not in use, and it keeps that slot for life
    (colour follows the scenario, never its position in the list)."""
    ss = st.session_state
    ids: list[str] = ss.setdefault("scenario_ids", [])
    if len(ids) >= MAX_SCENARIOS:
        return
    ss["scenario_seq"] = ss.get("scenario_seq", 0) + 1
    sid = f"s{ss['scenario_seq']}"
    used = {ss[f"{i}_slot"] for i in ids}
    if copy_from:
        ss[f"{sid}_name"] = f"{ss[f'{copy_from}_name']} (copy)"
        ss[f"{sid}_preset"] = ss[f"{copy_from}_preset"]
        ss[f"{sid}_w"] = dict(ss[f"{copy_from}_w"])
    else:
        taken = {ss.get(f"{i}_name") for i in ids}
        ss[f"{sid}_name"] = next(f"Portfolio {n}" for n in range(1, MAX_SCENARIOS + 2)
                                 if f"Portfolio {n}" not in taken)
        if ids:  # an added portfolio starts empty, to be filled in from scratch or from a preset
            ss[f"{sid}_preset"] = CUSTOM
            ss[f"{sid}_w"] = {f: 0 for f in FUND_ORDER}
        else:
            ss[f"{sid}_preset"] = DEFAULT_PRESET
            ss[f"{sid}_w"] = dict(PRESET_WEIGHTS[DEFAULT_PRESET])
    ss[f"{sid}_slot"] = next(i for i in range(MAX_SCENARIOS) if i not in used)
    ids.append(sid)
    _reset_editor()


def remove_scenario(sid: str) -> None:
    ss = st.session_state
    ss["scenario_ids"] = [i for i in ss["scenario_ids"] if i != sid]
    for k in _scenario_keys(sid):
        del ss[k]
    _reset_editor()


def apply_preset(sid: str) -> None:
    preset = st.session_state[f"w_{sid}_preset"]
    st.session_state[f"{sid}_preset"] = preset
    if preset in PRESET_WEIGHTS:
        st.session_state[f"{sid}_w"] = dict(PRESET_WEIGHTS[preset])
        _reset_editor()


def sync_name(sid: str) -> None:
    st.session_state[f"{sid}_name"] = st.session_state[f"w_{sid}_name"]


def even_split(sid: str) -> None:
    st.session_state[f"{sid}_w"] = even_within_categories(st.session_state[f"{sid}_w"], FUNDS_BY_CAT)
    _refresh_preset(sid)
    _reset_editor()


def on_table_edit(editor_key: str) -> None:
    ss = st.session_state
    ids = ss["scenario_ids"]
    new = apply_edits({sid: ss[f"{sid}_w"] for sid in ids}, ss[editor_key]["edited_rows"], FUND_ORDER)
    for sid in ids:
        if new[sid] != ss[f"{sid}_w"]:
            ss[f"{sid}_w"] = new[sid]
            _refresh_preset(sid)


def add_ai_portfolio() -> None:
    """Add the current AI proposal as a new portfolio (the advisor can then edit it like any other)."""
    ss = st.session_state
    prop: Proposal = ss["ai_proposal"]
    add_scenario()
    sid = ss["scenario_ids"][-1]
    who = ss.get("ai_client_name", "").strip()
    ss[f"{sid}_name"] = f"{who} — {prop.name}" if who else prop.name
    ss[f"{sid}_w"] = dict(prop.weights)
    _refresh_preset(sid)
    ss["ai_added"] = ss[f"{sid}_name"]


def add_risk_profile_portfolio(name: str, weights: dict[str, int]) -> None:
    """Add the risk questionnaire's recommended allocation as a new portfolio."""
    ss = st.session_state
    add_scenario()
    sid = ss["scenario_ids"][-1]
    ss[f"{sid}_name"] = name
    ss[f"{sid}_w"] = {f: int(weights.get(f, 0)) for f in FUND_ORDER}
    _refresh_preset(sid)
    ss["rp_added"] = name


# --------------------------------------------------------------------------------------
# Reading the scenarios for this run
# --------------------------------------------------------------------------------------
def collect() -> tuple[dict[str, str], dict[str, tuple[str, pd.Series]], dict[str, str], list[str]]:
    """Display names and colours for every portfolio, creating the first one on a new session.

    Returns (names, scenarios, colors, incomplete). Only portfolios whose weights add up to exactly 100% go into
    `scenarios` (sid -> (name, fund weights as fractions)), i.e. into the calculations and charts; the rest are
    listed in `incomplete` until they are finished on the Portfolios tab. `colors` maps sid (and "BM") to a colour.
    """
    ss = st.session_state
    if "scenario_ids" not in ss:
        add_scenario()
    names: dict[str, str] = {}
    scenarios: dict[str, tuple[str, pd.Series]] = {}
    colors: dict[str, str] = {"BM": BENCHMARK_COLOR}
    seen: set[str] = set()
    for sid in ss["scenario_ids"]:
        name = ss.get(f"{sid}_name") or "Untitled"
        while name in seen or name in U.benchmarks:
            name += " ′"
        seen.add(name)
        names[sid] = name
        colors[sid] = SCENARIO_COLORS[ss[f"{sid}_slot"]]
        if sum(ss[f"{sid}_w"].values()) == 100:
            scenarios[sid] = (name, to_fractions(ss[f"{sid}_w"]))
    incomplete = [names[sid] for sid in ss["scenario_ids"] if sid not in scenarios]
    return names, scenarios, colors, incomplete
