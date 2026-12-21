"""AI portfolio builder panel (shown on the Portfolios tab): client profile -> Claude -> draft portfolio."""

from __future__ import annotations

import os

import pandas as pd
import streamlit as st

from dashboard.scenarios import CAT_OF, FUND_ORDER, FUNDS_BY_CAT, MAX_SCENARIOS, U, add_ai_portfolio
from portfolio.advisor import (
    HORIZONS,
    KNOWLEDGE,
    LIQUIDITY,
    RISK_PROFILES,
    AdvisorError,
    ClientProfile,
    Proposal,
    propose_portfolio,
)
from portfolio.builder import category_totals


def anthropic_api_key() -> str | None:
    """From the environment, or from .streamlit/secrets.toml / Streamlit Cloud secrets."""
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        try:
            key = st.secrets.get("ANTHROPIC_API_KEY")
        except Exception:  # no secrets file at all
            key = None
    return key or None


@st.cache_resource
def anthropic_client(api_key: str):
    import anthropic

    return anthropic.Anthropic(api_key=api_key)


def ai_builder() -> None:
    ss = st.session_state
    with st.expander("✨ **AI portfolio builder** — draft a portfolio from a client profile",
                     expanded="ai_proposal" in ss):
        st.caption("Describe the client and Claude drafts a portfolio from the funds above, with a reason for "
                   "each holding. Review it, then add it to the table to analyse and edit like any other "
                   "portfolio. A draft for the advisor, not advice to the client.")
        api_key = anthropic_api_key()
        if not api_key:
            st.info("Set `ANTHROPIC_API_KEY` in the environment or in `.streamlit/secrets.toml` to turn this on.",
                    icon=":material/key:")

        with st.form("ai_form", border=False):
            c1, c2, c3 = st.columns(3)
            c1.text_input("Client name (stays in this app)", key="ai_client_name",
                          help="Only used to name the portfolio. It is not sent to the AI service.")
            c2.number_input("Age", 18, 100, 45, key="ai_age")
            c3.text_input("Occupation", key="ai_job", placeholder="e.g. Software engineer")
            c1.number_input("Annual income ($)", 0, 100_000_000, 150_000, step=10_000, key="ai_income")
            c2.number_input("Investable assets ($)", 0, 1_000_000_000, 500_000, step=50_000, key="ai_assets")
            c3.selectbox("Risk profile", RISK_PROFILES, index=2, key="ai_risk")
            c1.selectbox("Time horizon", HORIZONS, index=2, key="ai_horizon")
            c2.selectbox("Liquidity needs", LIQUIDITY, index=0, key="ai_liquidity")
            c3.selectbox("Investment knowledge", KNOWLEDGE, index=1, key="ai_knowledge")
            st.multiselect("Asset types to use", U.categories, default=U.categories, key="ai_categories",
                           help="Leave out a category to keep it out of the proposal.")
            st.text_area("Goals", key="ai_goals", height=80,
                         placeholder="e.g. Retire at 60 with $2M; fund a child's university in 8 years")
            st.text_area("Other notes and restrictions", key="ai_notes", height=80,
                         placeholder="e.g. Already holds a large employer stock position; prefers Canadian "
                                     "exposure; needs $50k for a home down payment in 2 years")
            st.caption("Everything except the client name is sent to Anthropic's API to draft the proposal.")
            submitted = st.form_submit_button("Draft portfolio", icon=":material/auto_awesome:", type="primary",
                                              disabled=not api_key)

        if submitted:
            if not ss["ai_categories"]:
                st.error("Pick at least one asset type.")
            else:
                profile = ClientProfile(
                    age=int(ss["ai_age"]), occupation=ss["ai_job"].strip(), annual_income=ss["ai_income"],
                    investable_assets=ss["ai_assets"], risk_profile=ss["ai_risk"], horizon=ss["ai_horizon"],
                    liquidity=ss["ai_liquidity"], knowledge=ss["ai_knowledge"], goals=ss["ai_goals"].strip(),
                    notes=ss["ai_notes"].strip(), allowed_categories=list(ss["ai_categories"]),
                )
                with st.spinner("Drafting a portfolio…"):
                    try:
                        ss["ai_proposal"] = propose_portfolio(anthropic_client(api_key), profile, U.mapping,
                                                              U.fund_returns, FUND_ORDER)
                        ss.pop("ai_added", None)
                    except AdvisorError as e:
                        st.error(str(e))

        prop: Proposal | None = ss.get("ai_proposal")
        if prop is None:
            return
        st.divider()
        st.markdown(f"#### {prop.name} · {prop.risk_level}")
        st.write(prop.summary)
        cats = category_totals(prop.weights, FUNDS_BY_CAT)
        st.caption(" · ".join(f"{c} **{v}%**" for c, v in cats.items()))
        st.dataframe(
            pd.DataFrame([{"Fund": U.label(f), "Category": CAT_OF[f], "Weight": prop.weights[f],
                           "Why": prop.rationale.get(f, "")}
                          for f in FUND_ORDER if prop.weights[f] > 0]),
            hide_index=True, width="stretch",
            column_config={"Weight": st.column_config.NumberColumn(format="%d%%", width="small"),
                           "Why": st.column_config.TextColumn(width="large")},
        )
        if prop.considerations:
            st.markdown("**Things to discuss**\n" + "\n".join(f"- {c}" for c in prop.considerations))
        for n in prop.notes:
            st.caption(f"Adjusted: {n}")
        full = len(ss["scenario_ids"]) >= MAX_SCENARIOS
        st.button("Add to portfolios", key="ai_add", icon=":material/add:", on_click=add_ai_portfolio,
                  disabled=full or "ai_added" in ss,
                  help=f"The table holds up to {MAX_SCENARIOS} portfolios; remove one first." if full else None)
        if "ai_added" in ss:
            st.success(f"Added **{ss['ai_added']}** to the table below. It now appears on every results page.")
