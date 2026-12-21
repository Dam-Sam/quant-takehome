"""Portfolios tab: build and edit the portfolio scenarios."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from dashboard.ai_builder import ai_builder
from dashboard.context import Context
from dashboard.scenarios import (
    CAT_OF,
    CUSTOM,
    FUND_ORDER,
    FUNDS_BY_CAT,
    MAX_SCENARIOS,
    PRESETS,
    U,
    add_scenario,
    apply_preset,
    even_split,
    on_table_edit,
    remove_scenario,
    sync_name,
)
from portfolio.builder import category_totals, even_within_categories, total_status


def preset_label(preset: str) -> str:
    """Short dropdown label that fits a portfolio card, e.g. "Conservative · 20/60/20" (Equity/FI/Alts %)."""
    if preset not in PRESETS:
        return preset
    mix = PRESETS[preset]
    return f"{preset.split(' — ')[0]} · {'/'.join(str(mix.get(c, 0)) for c in U.categories)}"


def render(ctx: Context) -> None:
    ss = st.session_state
    ids = ss["scenario_ids"]
    names, colors = ctx.names, ctx.colors
    st.markdown("Each column is a portfolio and each cell is a fund's share of the **whole portfolio** (%). "
                "Pick a model allocation as a starting point, then type over any cell. Category totals and a "
                "check that each portfolio adds up to 100% are below the table.")

    # One card per portfolio, in a fixed 5-slot row so cards keep their width; the next free slot holds "Add".
    st.html("<style>" + "".join(
        f".st-key-card_{sid} {{ border-top: 4px solid {colors[sid]}; }}"
        # Remove buttons: light Scotia-red tint (disabled one, for the last portfolio, keeps the default grey).
        f".st-key-{sid}_del button:enabled {{ background: #FDECEC; border-color: #F7B5B8; color: #B00D14; }}"
        f".st-key-{sid}_del button:enabled:hover {{ background: #FAD3D5; border-color: #EC111A; color: #B00D14; }}"
        for sid in ids) + "</style>")
    # A wrapping row of cards: side by side on wide screens, onto the next line (or stacked) on narrow ones.
    cards = st.container(horizontal=True, key="cards", gap="small")
    for sid in ids:
        with cards.container(border=True, key=f"card_{sid}"):
            ss[f"w_{sid}_name"] = ss[f"{sid}_name"]
            ss[f"w_{sid}_preset"] = ss[f"{sid}_preset"]
            st.text_input("Name", key=f"w_{sid}_name", on_change=sync_name, args=(sid,))
            st.selectbox("Starting point", [*PRESETS, CUSTOM], key=f"w_{sid}_preset", format_func=preset_label,
                         on_change=apply_preset, args=(sid,),
                         help="A model allocation, split evenly across each category's funds. The numbers are "
                              "Equity / Fixed Income / Alternatives %. Editing a cell switches this to Custom.")
            b = st.container(horizontal=True, gap="small")
            b.button(":material/balance:", key=f"{sid}_even", on_click=even_split, args=(sid,), width="stretch",
                        disabled=ss[f"{sid}_w"] == even_within_categories(ss[f"{sid}_w"], FUNDS_BY_CAT),
                        help="Even split: keep each category's total, spread it evenly across its funds.")
            b.button(":material/content_copy:", key=f"{sid}_dup", on_click=add_scenario, args=(sid,),
                        width="stretch", disabled=len(ids) >= MAX_SCENARIOS,
                        help="Duplicate: add a copy, then change one thing to see its effect.")
            b.button(":material/delete:", key=f"{sid}_del", on_click=remove_scenario, args=(sid,),
                        width="stretch", disabled=len(ids) <= 1, help="Remove this portfolio.")
    if len(ids) < MAX_SCENARIOS:
        cards.container(key="add_slot").button("Add portfolio", key="add_scenario", icon=":material/add:",
                                               on_click=add_scenario, width="stretch")

    ai_builder()

    table = pd.DataFrame({
        "Category": [CAT_OF[f] for f in FUND_ORDER],
        "Fund": [U.label(f) for f in FUND_ORDER],
        **{sid: [ss[f"{sid}_w"].get(f, 0) for f in FUND_ORDER] for sid in ids},
    })
    editor_key = f"weights_editor_{ss.get('editor_v', 0)}"
    st.data_editor(
        table, key=editor_key, on_change=on_table_edit, args=(editor_key,), hide_index=True, width="stretch",
        num_rows="fixed", disabled=["Category", "Fund"], column_order=["Fund", *ids, "Category"], height=38 + 35 * len(FUND_ORDER),
        column_config={
            "Category": st.column_config.TextColumn("Category", width="small"),
            "Fund": st.column_config.TextColumn("Fund", width="medium", pinned=True),
            **{sid: st.column_config.NumberColumn(names[sid], min_value=0, max_value=100, step=1, format="%d%%")
               for sid in ids},
        },
    )

    st.markdown("**Category totals**")
    rows = {}
    for sid in ids:
        cats = category_totals(ss[f"{sid}_w"], FUNDS_BY_CAT)
        total = sum(cats.values())
        rows[names[sid]] = {**{c: f"{v}%" for c, v in cats.items()}, "Total": f"{total}%",
                            "Check": total_status(total)[1]}
    st.dataframe(pd.DataFrame(rows), width="stretch")
    for sid in ids:
        total = sum(ss[f"{sid}_w"].values())
        level, msg = total_status(total)
        if level == "error":
            st.info(f"**{names[sid]}** is empty. Pick a starting point or type fund weights that add up to 100%. "
                    "It is left out of the results until then.")
        elif level == "warning":
            st.warning(f"**{names[sid]}**: {msg}. It is left out of the results until its weights add up "
                       "to exactly 100%.")
