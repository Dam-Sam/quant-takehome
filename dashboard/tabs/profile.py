"""Risk profile tab: a short questionnaire -> the client's risk profile -> a model allocation to add as a portfolio.

Scoring rules live in `portfolio/risk_profile.py`. Answers are kept in plain session-state keys (rp_{question}),
separate from the widget keys (w_rp_{question}), so they survive switching to another page and back.
"""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard.context import Context
from dashboard.scenarios import CAT_OF, FUND_ORDER, FUNDS_BY_CAT, MAX_SCENARIOS, U, add_risk_profile_portfolio
from dashboard.style import CATEGORY_COLORS, NEUTRAL, SCENARIO_COLORS, mon, pct, show
from portfolio.builder import to_fractions
from portfolio.engine import simulate_portfolio
from portfolio.metrics import compute_metrics, rolling_return
from portfolio.risk_profile import (
    PROFILE_BLURB,
    PROFILE_MIX,
    LEVEL_BOUNDS,
    PROFILES,
    QUESTIONS,
    RiskProfile,
    allocate,
    score_profile,
)

ILLIQUID = frozenset(U.mapping.loc[U.mapping["asset_type"].str.startswith("Private"), "fund"])
DIMENSIONS = {"capacity": ("Ability to take risk", "The client's circumstances: how much risk they can afford."),
              "tolerance": ("Willingness to take risk", "The client's attitude: how much risk they are comfortable "
                                                        "with.")}


def _sync(key: str) -> None:
    st.session_state[f"rp_{key}"] = st.session_state[f"w_rp_{key}"]


def _reset() -> None:
    for k in [k for k in st.session_state.keys() if isinstance(k, str) and k.startswith(("rp_", "w_rp_"))]:
        del st.session_state[k]


def questionnaire() -> dict[str, int | None]:
    ss = st.session_state
    answers: dict[str, int | None] = {}
    for col, (dim, (title, caption)) in zip(st.columns(2, gap="large"), DIMENSIONS.items()):
        with col.container(border=True):
            st.markdown(f"#### {title}")
            st.caption(caption)
            for i, q in enumerate([q for q in QUESTIONS if q.dimension == dim], start=1):
                stored = ss.get(f"rp_{q.key}")
                choice = st.radio(f"{i}. {q.text}", q.options, key=f"w_rp_{q.key}", help=q.help or None,
                                  index=q.options.index(stored) if stored in q.options else None,
                                  on_change=_sync, args=(q.key,))
                answers[q.key] = None if choice is None else q.options.index(choice)
    return answers


def scale_chart(rp: RiskProfile) -> go.Figure:
    """The five profiles as bands on a 1–5 scale, with the ability and willingness scores and the result marked."""
    fig = go.Figure()
    for i, name in enumerate(PROFILES, start=1):
        chosen = name == rp.profile
        fig.add_shape(type="rect", x0=i - 0.5, x1=i + 0.5, y0=0, y1=1, line=dict(width=0), layer="below",
                      fillcolor=SCENARIO_COLORS[0] if chosen else NEUTRAL, opacity=0.9 if chosen else 0.18)
        fig.add_annotation(x=i, y=0.5, text=f"<b>{name}</b>" if chosen else name, showarrow=False,
                           font=dict(size=12, color="white" if chosen else None))
    for score, label, y, symbol, color in ((rp.capacity_score, "Ability", 1.35, "triangle-down", SCENARIO_COLORS[1]),
                                           (rp.tolerance_score, "Willingness", -0.35, "triangle-up",
                                            SCENARIO_COLORS[2])):
        # Map the 1–5 average onto the bands: each band covers the score range that leads to it.
        x = _band_position(score)
        fig.add_scatter(x=[x], y=[y], mode="markers+text", marker=dict(symbol=symbol, size=16, color=color),
                        text=[f"{label} {score:.1f}"], textposition="top center" if y > 1 else "bottom center",
                        hoverinfo="skip", showlegend=False)
    fig.update_layout(height=170, margin=dict(l=8, r=8, t=8, b=8), plot_bgcolor="rgba(0,0,0,0)",
                      xaxis=dict(range=[0.5, 5.5], visible=False, fixedrange=True),
                      yaxis=dict(range=[-1.1, 2.1], visible=False, fixedrange=True))
    return fig


def _band_position(score: float) -> float:
    """Position on the chart (band centres at 1..5) for an average score, consistent with LEVEL_BOUNDS."""
    edges = [1.0, *LEVEL_BOUNDS, 5.0]
    for lvl in range(1, 6):
        lo, hi = edges[lvl - 1], edges[lvl]
        if score <= hi or lvl == 5:
            return lvl - 0.5 + (score - lo) / (hi - lo) if hi > lo else float(lvl)
    return 5.0


def history(ctx: Context, weights: dict[str, int]) -> dict[str, float]:
    """Headline statistics for a set of fund weights over the selected period, with the sidebar's settings."""
    r = simulate_portfolio(ctx.window, to_fractions(weights), ctx.rebalance)["return"]
    m = compute_metrics(r, ctx.rf, ctx.bm)
    m["Worst 12 months"] = float(rolling_return(r, 12).min()) if len(r) >= 12 else float("nan")
    return m


def render(ctx: Context) -> None:
    ss = st.session_state
    st.markdown("Ten questions to place the client on a five-step risk scale and suggest a starting allocation. "
                "The profile is the **lower** of the client's *ability* and *willingness* to take risk.")
    answers = questionnaire()
    done = sum(a is not None for a in answers.values())
    c1, c2 = st.columns([4, 1], vertical_alignment="center")
    c1.progress(done / len(QUESTIONS), text=f"{done} of {len(QUESTIONS)} questions answered")
    c2.button("Clear answers", key="rp_reset", icon=":material/restart_alt:", on_click=_reset, width="stretch")
    if done < len(QUESTIONS):
        st.info("Answer every question to see the client's risk profile and suggested allocation.",
                icon=":material/quiz:")
        return

    rp = score_profile(answers, FUNDS_BY_CAT, ILLIQUID)
    st.divider()
    st.subheader(f"Risk profile: {rp.profile}")
    st.write(PROFILE_BLURB[rp.profile])
    show(scale_chart(rp))
    st.caption(f"Ability to take risk: **{rp.capacity_profile}** ({rp.capacity_score:.1f} / 5) · "
               f"Willingness to take risk: **{rp.tolerance_profile}** ({rp.tolerance_score:.1f} / 5)")
    for reason in rp.reasons:
        st.markdown(f"- {reason}")

    left, right = st.columns(2, gap="large")
    with left:
        st.markdown("**Suggested allocation**")
        mix = rp.category_mix
        fig = go.Figure(go.Bar(x=[mix[c] / 100 for c in U.categories], y=U.categories, orientation="h",
                               marker_color=CATEGORY_COLORS[:len(U.categories)],
                               text=[f"{mix[c]}%" for c in U.categories], textposition="outside",
                               hoverinfo="skip"))
        fig.update_layout(height=150, margin=dict(l=8, r=40, t=8, b=8),
                          xaxis=dict(range=[0, 1.1], visible=False, fixedrange=True),
                          yaxis=dict(autorange="reversed", fixedrange=True))
        show(fig)
        st.dataframe(pd.DataFrame([{"Fund": U.label(f), "Category": CAT_OF[f], "Weight": rp.weights[f]}
                                   for f in FUND_ORDER if rp.weights[f] > 0]),
                     hide_index=True, width="stretch",
                     column_config={"Weight": st.column_config.NumberColumn(format="%d%%")})

    exclude = ILLIQUID if rp.illiquid_excluded else frozenset()
    stats = {name: history(ctx, allocate(PROFILE_MIX[name], FUNDS_BY_CAT, exclude)) for name in PROFILES}
    m = stats[rp.profile]  # same weights as rp.weights
    with right:
        st.markdown(f"**How this mix did, {mon(ctx.window.index[0])} – {mon(ctx.window.index[-1])}**")
        k1, k2 = st.columns(2)
        k1.metric("Annualized return", pct(m["Annualized Return"]))
        k2.metric("Volatility", pct(m["Annualized Volatility"]))
        k1.metric("Worst decline", pct(m["Max Drawdown"]))
        k2.metric("Worst 12 months", pct(m["Worst 12 months"]))
        dd = abs(m["Max Drawdown"])
        if rp.loss_limit is None:
            st.success("The client did not set a limit on losses.", icon=":material/check_circle:")
        elif dd <= rp.loss_limit:
            st.success(f"Its worst decline ({pct(-dd)}) is within the {pct(rp.loss_limit, 0)} fall the client "
                       "said they could live with.", icon=":material/check_circle:")
        else:
            within = [p for p in PROFILES if abs(stats[p]["Max Drawdown"]) <= rp.loss_limit]
            if within:
                alt = f"Profiles that stayed within it over this period: **{', '.join(within)}**."
            else:
                shallowest = min(abs(v["Max Drawdown"]) for v in stats.values())
                alt = (f"**None** of the five profiles stayed within it over this period (the shallowest worst "
                       f"decline was {pct(-shallowest)}), so the expectation itself is worth discussing.")
            st.warning(f"Its worst decline ({pct(-dd)}) is **deeper** than the {pct(rp.loss_limit, 0)} fall the "
                       f"client said they could live with. {alt}", icon=":material/warning:")
        st.caption(f"Past results over the period and rebalancing chosen in the sidebar ({ctx.reb_label.lower()}). "
                   "Not a forecast.")

    st.markdown("**All five profiles over the same period**")
    rows = []
    for name, pm in stats.items():
        mix = PROFILE_MIX[name]
        rows.append({"Profile": f"★ {name}" if name == rp.profile else name,
                     "Eq / FI / Alt": " / ".join(str(mix[c]) for c in U.categories),
                     "Ann. return": pct(pm["Annualized Return"]), "Volatility": pct(pm["Annualized Volatility"]),
                     "Worst decline": pct(pm["Max Drawdown"]), "Worst 12 months": pct(pm["Worst 12 months"])})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.caption("★ = recommended. Compare rows to see how much return a more conservative mix gives up, and "
               "whether its declines were actually smaller over this period." + (" Private funds are left out of every row, as above." if rp.illiquid_excluded else ""))

    name = f"{rp.profile} (risk profile)"
    full = len(ss["scenario_ids"]) >= MAX_SCENARIOS
    exists = name in ctx.names.values()
    st.button("Add as portfolio", key="rp_add", icon=":material/add:", type="primary",
              on_click=add_risk_profile_portfolio, args=(name, rp.weights), disabled=full or exists,
              help=(f"The table holds up to {MAX_SCENARIOS} portfolios; remove one first." if full
                    else "Already in the table." if exists else
                    "Adds this allocation as a new portfolio, to compare and edit on every page."))
    if ss.get("rp_added") == name and exists:
        st.success(f"Added **{name}**. It now appears on every results page; edit it on the Portfolios tab.")
