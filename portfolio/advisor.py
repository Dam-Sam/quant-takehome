"""AI-assisted portfolio proposals: turn a client profile into fund weights with Claude.

Kept apart from the UI (no Streamlit) so the prompt, the parsing and the weight clean-up can be tested
without a network call: `propose_portfolio` takes the client object as an argument, so tests pass a fake.

The model only proposes. Every weight it returns is checked against the fund list and rounded to whole
percentages that add up to exactly 100, the same format the builder table uses.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Mapping, Sequence

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field

MODEL = "claude-sonnet-5-5"
EFFORT = "medium"  # a proposal in a client meeting should come back in well under a minute
MAX_TOKENS = 16000
FALLBACK_BETA = "server-side-fallback-2026-07-01"

RISK_PROFILES = ["Conservative", "Moderately conservative", "Balanced", "Growth", "Aggressive"]
HORIZONS = ["Under 3 years", "3–5 years", "5–10 years", "10–20 years", "20+ years"]
LIQUIDITY = ["Low — no withdrawals expected", "Moderate — occasional withdrawals", "High — regular withdrawals"]
KNOWLEDGE = ["Limited", "Moderate", "Experienced"]


# --------------------------------------------------------------------------------------
# Input
# --------------------------------------------------------------------------------------
@dataclass
class ClientProfile:
    """What the advisor types in. The client's name is deliberately not part of it: it never leaves the app."""

    age: int
    occupation: str
    annual_income: float
    investable_assets: float
    risk_profile: str
    horizon: str
    liquidity: str
    knowledge: str
    goals: str
    notes: str = ""
    allowed_categories: list[str] = field(default_factory=list)  # empty = every category may be used


# --------------------------------------------------------------------------------------
# Output schema (structured output: the API guarantees a response that parses into this)
# --------------------------------------------------------------------------------------
class FundAllocation(BaseModel):
    fund: str = Field(description="Fund id exactly as listed, e.g. 'Fund1'.")
    weight_pct: int = Field(description="Share of the whole portfolio, whole percent 0–100.")
    rationale: str = Field(description="One sentence on why this fund and this size, tied to the client.")


class PortfolioProposal(BaseModel):
    portfolio_name: str = Field(description="Short name for the portfolio, 2–4 words, no client name.")
    risk_level: Literal["Conservative", "Moderately conservative", "Balanced", "Growth", "Aggressive"]
    summary: str = Field(description="2–3 sentences an advisor can read out to the client.")
    allocations: list[FundAllocation]
    key_considerations: list[str] = Field(description="3–5 short points: trade-offs, risks, what to revisit.")


@dataclass
class Proposal:
    """A cleaned-up proposal, ready to drop into the builder."""

    name: str
    risk_level: str
    summary: str
    weights: dict[str, int]  # every fund in the universe, whole %, sums to 100
    rationale: dict[str, str]  # fund -> why (funds with weight > 0 only)
    considerations: list[str]
    notes: list[str]  # anything the clean-up changed, shown to the advisor


class AdvisorError(Exception):
    """A proposal could not be produced; the message is safe to show in the UI."""


# --------------------------------------------------------------------------------------
# Prompt
# --------------------------------------------------------------------------------------
SYSTEM_PROMPT = """\
You help a licensed wealth advisor draft a starting-point portfolio for a client, using only the funds \
listed. The advisor reviews and edits every proposal before it is shown to the client; it is not advice \
given directly to the client.

How to build the proposal:
- Match the overall stock / bond / alternatives mix to the client's risk profile, time horizon, age, \
liquidity needs and goals. Where these conflict (e.g. an "Aggressive" profile with a 2-year horizon), \
lean toward the more cautious reading and say so in key_considerations.
- Private Equity, Private Credit and Private Infrastructure are illiquid: money can be locked up for \
years. Keep them small or at zero for clients with short horizons or high liquidity needs, and keep the \
three combined at or below 30% for anyone. Their historical volatility is understated because their \
returns are smoothed appraisal values; do not treat their low volatility as low risk.
- Diversify within each asset class rather than putting a whole category into one fund, unless the \
client's notes say otherwise.
- Use only fund ids from the list. Weights are whole percentages that add up to exactly 100. Leave out \
funds you would give 0%.
- Respect any categories the advisor has excluded and any restrictions in the notes.
- Historical figures are context, not forecasts. Do not promise returns.
- Write rationales and the summary in plain language a client would follow, no jargon without a gloss.
"""


def fund_stats(fund_returns: pd.DataFrame) -> pd.DataFrame:
    """Annualised return, volatility and worst drawdown of each fund over its full history (returns in decimals)."""
    r = fund_returns
    growth = (1 + r.fillna(0)).cumprod()
    dd = (growth / growth.cummax().clip(lower=1.0) - 1).min()
    n = r.count()
    return pd.DataFrame({
        "ann_return": (1 + r).prod() ** (12 / n) - 1,
        "ann_vol": r.std() * np.sqrt(12),
        "max_drawdown": dd,
        "months": n,
    })


def build_user_prompt(profile: ClientProfile, mapping: pd.DataFrame, stats: pd.DataFrame) -> str:
    """The per-request message: fund list with history, then the client profile."""
    rows = []
    for _, m in mapping.iterrows():
        s = stats.loc[m["fund"]] if m["fund"] in stats.index else None
        hist = (f"{s['ann_return']:.1%} ann. return, {s['ann_vol']:.1%} volatility, "
                f"{s['max_drawdown']:.1%} worst drawdown over {int(s['months'])} months"
                if s is not None else "no history")
        rows.append(f"- {m['fund']} | {m['category']} | {m['asset_type']} | {hist}")
    allowed = ", ".join(profile.allowed_categories) if profile.allowed_categories else "all categories"
    return (
        "<funds>\n" + "\n".join(rows) + "\n</funds>\n\n"
        "<client_profile>\n"
        f"Age: {profile.age}\n"
        f"Occupation: {profile.occupation or 'not given'}\n"
        f"Annual income: ${profile.annual_income:,.0f}\n"
        f"Investable assets: ${profile.investable_assets:,.0f}\n"
        f"Risk profile (from the advisor's risk questionnaire): {profile.risk_profile}\n"
        f"Time horizon: {profile.horizon}\n"
        f"Liquidity needs: {profile.liquidity}\n"
        f"Investment knowledge: {profile.knowledge}\n"
        f"Categories allowed: {allowed}\n"
        f"Goals: {profile.goals or 'not given'}\n"
        f"Other notes and restrictions: {profile.notes or 'none'}\n"
        "</client_profile>\n\n"
        "Draft the portfolio."
    )


# --------------------------------------------------------------------------------------
# Clean-up
# --------------------------------------------------------------------------------------
def to_whole_percent(raw: Mapping[str, float], total: int = 100) -> dict[str, int]:
    """Scale non-negative weights to whole numbers summing to exactly `total` (largest-remainder rounding)."""
    clean = {f: max(float(v), 0.0) for f, v in raw.items()}
    s = sum(clean.values())
    if s <= 0:
        return {f: 0 for f in clean}
    exact = {f: v / s * total for f, v in clean.items()}
    out = {f: int(np.floor(v)) for f, v in exact.items()}
    short = total - sum(out.values())
    for f in sorted(exact, key=lambda f: exact[f] - out[f], reverse=True)[:short]:
        out[f] += 1
    return out


def clean_proposal(parsed: PortfolioProposal, fund_order: Sequence[str], cat_of: Mapping[str, str],
                   allowed_categories: Sequence[str] = ()) -> Proposal:
    """Check the model's weights against the fund list and make them a valid builder portfolio."""
    notes: list[str] = []
    raw: dict[str, float] = {}
    rationale: dict[str, str] = {}
    known = set(fund_order)
    for a in parsed.allocations:
        fund = a.fund.strip()
        if fund not in known:
            notes.append(f"Ignored unknown fund '{fund}'.")
            continue
        if allowed_categories and cat_of[fund] not in allowed_categories:
            notes.append(f"Removed {fund} ({cat_of[fund]}), a category you excluded.")
            continue
        raw[fund] = raw.get(fund, 0) + max(a.weight_pct, 0)
        if a.weight_pct > 0:
            rationale[fund] = a.rationale
    if sum(raw.values()) <= 0:
        raise AdvisorError("The proposal didn't contain any usable fund weights. Try again or add more detail.")
    if sum(raw.values()) != 100:
        notes.append(f"Weights added up to {sum(raw.values()):g}%; scaled to 100%.")
    weights = {f: 0 for f in fund_order} | to_whole_percent(raw)
    rationale = {f: r for f, r in rationale.items() if weights[f] > 0}
    return Proposal(name=parsed.portfolio_name.strip() or "AI proposal", risk_level=parsed.risk_level,
                    summary=parsed.summary, weights=weights, rationale=rationale,
                    considerations=list(parsed.key_considerations), notes=notes)


# --------------------------------------------------------------------------------------
# API call
# --------------------------------------------------------------------------------------
def propose_portfolio(client, profile: ClientProfile, mapping: pd.DataFrame, fund_returns: pd.DataFrame,
                      fund_order: Sequence[str]) -> Proposal:
    """Ask Claude for a proposal and return it cleaned up. `client` is an `anthropic.Anthropic` (or a fake)."""
    import anthropic

    try:
        response = client.beta.messages.parse(
            model=MODEL,
            max_tokens=MAX_TOKENS,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user",
                       "content": build_user_prompt(profile, mapping, fund_stats(fund_returns))}],
            output_config={"effort": EFFORT},
            output_format=PortfolioProposal,
            # On a safety decline, the API re-runs the request on a fallback model inside the same call.
            betas=[FALLBACK_BETA],
            fallbacks="default",
        )
    except anthropic.AuthenticationError as e:
        raise AdvisorError("The Anthropic API key was rejected. Check ANTHROPIC_API_KEY.") from e
    except anthropic.PermissionDeniedError as e:
        raise AdvisorError("This API key can't use the model. Check the key's workspace permissions.") from e
    except anthropic.RateLimitError as e:
        raise AdvisorError("The AI service is busy (rate limited). Wait a moment and try again.") from e
    except anthropic.BadRequestError as e:
        raise AdvisorError(f"The request was rejected: {e.message}") from e
    except anthropic.APIStatusError as e:
        raise AdvisorError(f"The AI service returned an error ({e.status_code}). Try again shortly.") from e
    except anthropic.APIConnectionError as e:
        raise AdvisorError("Couldn't reach the AI service. Check the network connection.") from e

    if response.stop_reason == "refusal":
        raise AdvisorError("The model declined to draft this portfolio. Rephrase the notes and try again.")
    if response.stop_reason == "max_tokens" or response.parsed_output is None:
        raise AdvisorError("The proposal came back incomplete. Try again.")

    cat_of = dict(zip(mapping["fund"], mapping["category"]))
    return clean_proposal(response.parsed_output, fund_order, cat_of, profile.allowed_categories)
