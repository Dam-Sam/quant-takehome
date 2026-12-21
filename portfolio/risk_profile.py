"""Risk profile questionnaire: answers -> risk profile -> model allocation (no Streamlit, so it can be unit-tested).

The questionnaire follows the usual know-your-client split into two dimensions:
- **Ability to take risk** (capacity): time horizon, age, income stability, withdrawals, share of savings.
- **Willingness to take risk** (tolerance): reaction to a fall, largest acceptable loss, goal, experience, and a
  choice between return ranges.

Each answer scores 1 (least risk) to 5 (most risk). Each dimension's average maps to one of five profiles, and the
client's profile is the **lower** of the two: a client who is willing but not able to take risk (or able but not
willing) is placed at the level they can actually live with. Two hard rules then cap the profile:
a horizon under 3 years caps it at Conservative, and 3–5 years at Moderately conservative.

If the client needs regular withdrawals or the horizon is under 3 years, the private (illiquid) funds are left out
and their share of the category goes to the category's liquid funds.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping, Sequence

from portfolio.builder import equal_split

PROFILES = ["Conservative", "Moderately conservative", "Balanced", "Growth", "Aggressive"]

# Category mix (% of the whole portfolio) for each profile. Conservative, Balanced and Growth match the builder's
# presets, so the two read the same way; the other two sit between / beyond them.
PROFILE_MIX: dict[str, dict[str, int]] = {
    "Conservative": {"Equity": 20, "Fixed Income": 60, "Alternatives": 20},
    "Moderately conservative": {"Equity": 30, "Fixed Income": 45, "Alternatives": 25},
    "Balanced": {"Equity": 40, "Fixed Income": 20, "Alternatives": 40},
    "Growth": {"Equity": 60, "Fixed Income": 10, "Alternatives": 30},
    "Aggressive": {"Equity": 80, "Fixed Income": 0, "Alternatives": 20},
}

PROFILE_BLURB = {
    "Conservative": "Protecting capital comes first; accepts low returns to keep declines small.",
    "Moderately conservative": "Mostly stability, with some growth; small to moderate declines are acceptable.",
    "Balanced": "Equal weight on growth and stability; accepts moderate declines along the way.",
    "Growth": "Long-term growth first; accepts sizeable declines and longer recoveries.",
    "Aggressive": "Maximum long-term growth; accepts large, prolonged declines.",
}

# Upper bounds of the average score (1–5) for levels 1–4; anything above the last bound is level 5.
LEVEL_BOUNDS = (1.8, 2.6, 3.4, 4.2)


@dataclass(frozen=True)
class Question:
    key: str
    dimension: str  # "capacity" or "tolerance"
    text: str
    options: tuple[str, ...]  # option i scores i + 1
    help: str = ""


QUESTIONS: tuple[Question, ...] = (
    # Ability to take risk
    Question("horizon", "capacity", "When will the client need most of this money?",
             ("In under 3 years", "In 3–5 years", "In 5–10 years", "In 10–20 years", "In 20+ years"),
             "The longer the horizon, the more time there is to recover from a decline."),
    Question("age", "capacity", "Client's age",
             ("75 or over", "65–74", "50–64", "35–49", "Under 35")),
    Question("income", "capacity", "How secure is the client's income over the next few years?",
             ("No regular income", "Uncertain", "Fairly stable", "Stable", "Very secure, with room to save")),
    Question("withdrawals", "capacity", "How much will the client withdraw from this portfolio?",
             ("Regular withdrawals above 5% a year", "Regular withdrawals up to 5% a year",
              "Occasional withdrawals", "Rarely, if ever", "None; adding to it regularly"),
             "Regular withdrawals mean selling during declines, and make illiquid private funds unsuitable."),
    Question("share", "capacity", "What share of the client's total savings is this portfolio?",
             ("More than 75%", "50–75%", "25–50%", "10–25%", "Under 10%")),
    # Willingness to take risk
    Question("reaction", "tolerance", "If the portfolio fell 20% in a few months, the client would most likely…",
             ("Sell everything", "Sell some to limit further losses", "Do nothing and wait",
              "Hold, and rebalance back to target", "Invest more while prices are low")),
    Question("max_loss", "tolerance",
             "What is the largest fall in value the client could live with without changing plans?",
             ("Under 5%", "5–10%", "10–15%", "15–25%", "More than 25%"),
             "Compared below with the worst decline the recommended mix actually had."),
    Question("goal", "tolerance", "What is the main goal for this money?",
             ("Preserve capital", "Income, with a little growth", "Balance of growth and stability",
              "Long-term growth", "Maximum long-term growth")),
    Question("experience", "tolerance", "How much investing experience does the client have?",
             ("None", "Savings accounts and GICs only", "Some mutual funds or ETFs",
              "Regularly invests in stocks and funds", "Extensive, including private markets")),
    Question("range", "tolerance", "Which range of one-year outcomes would the client prefer?",
             ("Between −2% and +6%", "Between −6% and +10%", "Between −12% and +16%",
              "Between −20% and +24%", "Between −30% and +34%"),
             "Higher possible gains always come with deeper possible losses."),
)
QUESTION_BY_KEY = {q.key: q for q in QUESTIONS}

# Answer to "max_loss" (score 1–5) -> largest acceptable decline, as a positive fraction (None = no stated limit).
LOSS_LIMIT = {1: 0.05, 2: 0.10, 3: 0.15, 4: 0.25, 5: None}


@dataclass
class RiskProfile:
    capacity_score: float      # average of the ability answers, 1–5
    tolerance_score: float     # average of the willingness answers, 1–5
    capacity_profile: str
    tolerance_profile: str
    profile: str               # final profile, after taking the lower of the two and applying the caps
    category_mix: dict[str, int]
    weights: dict[str, int]    # fund -> % of the whole portfolio, whole numbers adding up to 100
    loss_limit: float | None   # largest acceptable decline (positive fraction), None if no stated limit
    illiquid_excluded: bool
    reasons: list[str] = field(default_factory=list)

    @property
    def level(self) -> int:
        return PROFILES.index(self.profile) + 1


def level_of(score: float) -> int:
    """Average score (1–5) -> profile level (1–5)."""
    return 1 + sum(score > b for b in LEVEL_BOUNDS)


def allocate(category_pcts: Mapping[str, int], funds_by_cat: Mapping[str, Sequence[str]],
             exclude: set[str] | frozenset[str] = frozenset()) -> dict[str, int]:
    """Fund weights for a category mix, split evenly over each category's funds that aren't excluded.

    A category whose funds are all excluded hands its share to the remaining funds of every other category,
    split evenly, so the total stays exactly 100. Every fund in `funds_by_cat` appears in the result (0 if unused).
    """
    out = {f: 0 for funds in funds_by_cat.values() for f in funds}
    orphaned = 0
    for cat, funds in funds_by_cat.items():
        pct = int(category_pcts.get(cat, 0))
        allowed = [f for f in funds if f not in exclude]
        if allowed:
            for f, v in zip(allowed, equal_split(len(allowed), pct)):
                out[f] += v
        else:
            orphaned += pct
    if orphaned:
        allowed = [f for f in out if f not in exclude]
        if not allowed:
            raise ValueError("Every fund is excluded; there is nothing to invest in.")
        for f, v in zip(allowed, equal_split(len(allowed), orphaned)):
            out[f] += v
    return out


def score_profile(answers: Mapping[str, int], funds_by_cat: Mapping[str, Sequence[str]],
                  illiquid: set[str] | frozenset[str] = frozenset()) -> RiskProfile:
    """Turn questionnaire answers ({question key: option index, 0-based}) into a risk profile and allocation.

    Every question must be answered. `illiquid` lists the funds left out when the client needs liquidity.
    """
    missing = [q.key for q in QUESTIONS if answers.get(q.key) is None]
    if missing:
        raise ValueError(f"Unanswered questions: {', '.join(missing)}")
    scores = {}
    for q in QUESTIONS:
        i = int(answers[q.key])
        if not 0 <= i < len(q.options):
            raise ValueError(f"Answer {i} is out of range for question {q.key!r}")
        scores[q.key] = i + 1

    def avg(dim: str) -> float:
        vals = [scores[q.key] for q in QUESTIONS if q.dimension == dim]
        return sum(vals) / len(vals)

    cap, tol = avg("capacity"), avg("tolerance")
    cap_lvl, tol_lvl = level_of(cap), level_of(tol)
    lvl = min(cap_lvl, tol_lvl)
    reasons: list[str] = []
    if cap_lvl < tol_lvl:
        reasons.append(f"The client is willing to take more risk ({PROFILES[tol_lvl - 1]}) than their "
                       f"circumstances allow ({PROFILES[cap_lvl - 1]}), so the lower of the two is used.")
    elif tol_lvl < cap_lvl:
        reasons.append(f"The client's circumstances could support more risk ({PROFILES[cap_lvl - 1]}) than "
                       f"they are comfortable with ({PROFILES[tol_lvl - 1]}), so the lower of the two is used.")

    horizon = scores["horizon"]
    cap_by_horizon = {1: 1, 2: 2}.get(horizon)
    if cap_by_horizon and lvl > cap_by_horizon:
        lvl = cap_by_horizon
        reasons.append(f"A horizon of {QUESTION_BY_KEY['horizon'].options[horizon - 1].lower()} caps the "
                       f"profile at {PROFILES[lvl - 1]}: there may not be time to recover from a decline.")

    illiquid_excluded = bool(illiquid) and (scores["withdrawals"] <= 2 or horizon == 1)
    if illiquid_excluded:
        why = "regular withdrawals" if scores["withdrawals"] <= 2 else "a horizon under 3 years"
        reasons.append(f"Private (illiquid) funds are left out because of {why}; their share of Alternatives "
                       "goes to the liquid alternatives fund instead.")

    profile = PROFILES[lvl - 1]
    mix = dict(PROFILE_MIX[profile])
    return RiskProfile(
        capacity_score=cap, tolerance_score=tol,
        capacity_profile=PROFILES[cap_lvl - 1], tolerance_profile=PROFILES[tol_lvl - 1],
        profile=profile, category_mix=mix,
        weights=allocate(mix, funds_by_cat, illiquid if illiquid_excluded else frozenset()),
        loss_limit=LOSS_LIMIT[scores["max_loss"]], illiquid_excluded=illiquid_excluded, reasons=reasons,
    )
