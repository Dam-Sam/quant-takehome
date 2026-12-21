"""AI portfolio builder: prompt, clean-up and API handling, tested with a fake client (no network)."""

from types import SimpleNamespace

import pandas as pd
import pytest

from portfolio.advisor import (
    AdvisorError,
    ClientProfile,
    FundAllocation,
    PortfolioProposal,
    build_user_prompt,
    clean_proposal,
    fund_stats,
    propose_portfolio,
    to_whole_percent,
)
from portfolio.data import load_universe

U = load_universe()
ORDER = list(U.mapping["fund"])
CAT_OF = dict(zip(U.mapping["fund"], U.mapping["category"]))
PROFILE = ClientProfile(age=52, occupation="Dentist", annual_income=300_000, investable_assets=1_200_000,
                        risk_profile="Balanced", horizon="10–20 years", liquidity="Low — no withdrawals expected",
                        knowledge="Moderate", goals="Retire at 62", notes="No high yield")


def proposal(*allocs, name="Steady Growth"):
    return PortfolioProposal(portfolio_name=name, risk_level="Balanced", summary="A balanced mix.",
                             allocations=[FundAllocation(fund=f, weight_pct=w, rationale=f"why {f}")
                                          for f, w in allocs],
                             key_considerations=["Rates", "Liquidity"])


class FakeClient:
    """Records the request and returns a canned response shaped like the SDK's ParsedBetaMessage."""

    def __init__(self, parsed=None, stop_reason="end_turn", error=None):
        self.calls = []
        self.error = error
        self.response = SimpleNamespace(parsed_output=parsed, stop_reason=stop_reason)
        self.beta = SimpleNamespace(messages=SimpleNamespace(parse=self._parse))

    def _parse(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return self.response


def test_to_whole_percent_sums_exactly():
    assert to_whole_percent({"a": 1, "b": 1, "c": 1}) == {"a": 34, "b": 33, "c": 33}
    assert to_whole_percent({"a": 30, "b": 30}) == {"a": 50, "b": 50}
    assert to_whole_percent({"a": -5, "b": 10}) == {"a": 0, "b": 100}
    assert to_whole_percent({"a": 0}) == {"a": 0}


def test_fund_stats_covers_every_fund():
    s = fund_stats(U.fund_returns)
    assert set(s.index) == set(ORDER)
    assert (s["ann_vol"] > 0).all() and (s["max_drawdown"] <= 0).all()


def test_prompt_lists_funds_and_profile_but_not_the_client_name():
    p = build_user_prompt(PROFILE, U.mapping, fund_stats(U.fund_returns))
    for f in ORDER:
        assert f"- {f} |" in p
    assert "Age: 52" in p and "Dentist" in p and "No high yield" in p and "$1,200,000" in p
    assert "Categories allowed: all categories" in p


def test_clean_proposal_valid_weights_pass_through():
    out = clean_proposal(proposal(("Fund1", 40), ("Fund7", 35), ("Fund11", 25)), ORDER, CAT_OF)
    assert out.weights["Fund1"] == 40 and sum(out.weights.values()) == 100
    assert set(out.weights) == set(ORDER)  # every fund present, zeros included
    assert set(out.rationale) == {"Fund1", "Fund7", "Fund11"}
    assert out.notes == []


def test_clean_proposal_drops_unknown_and_excluded_then_rescales():
    out = clean_proposal(proposal(("Fund1", 50), ("Fund99", 20), ("Fund2", 30)), ORDER, CAT_OF,
                         allowed_categories=["Equity", "Fixed Income"])
    assert out.weights["Fund1"] == 100 and out.weights["Fund2"] == 0
    assert any("Fund99" in n for n in out.notes) and any("Fund2" in n for n in out.notes)
    assert any("scaled to 100%" in n for n in out.notes)


def test_clean_proposal_with_nothing_usable_raises():
    with pytest.raises(AdvisorError):
        clean_proposal(proposal(("Nope", 100)), ORDER, CAT_OF)


def test_propose_portfolio_sends_structured_request():
    client = FakeClient(parsed=proposal(("Fund1", 60), ("Fund9", 40)))
    out = propose_portfolio(client, PROFILE, U.mapping, U.fund_returns, ORDER)
    assert out.name == "Steady Growth" and out.weights["Fund9"] == 40
    (call,) = client.calls
    assert call["model"] == "claude-sonnet-5-5"
    assert call["output_format"] is PortfolioProposal
    assert call["fallbacks"] == "default"


@pytest.mark.parametrize("stop", ["refusal", "max_tokens"])
def test_propose_portfolio_bad_stop_reason(stop):
    client = FakeClient(parsed=proposal(("Fund1", 100)), stop_reason=stop)
    with pytest.raises(AdvisorError):
        propose_portfolio(client, PROFILE, U.mapping, U.fund_returns, ORDER)


def test_propose_portfolio_connection_error_is_friendly():
    import anthropic
    import httpx2

    err = anthropic.APIConnectionError(request=httpx2.Request("POST", "https://api.anthropic.com"))
    with pytest.raises(AdvisorError, match="Couldn't reach"):
        propose_portfolio(FakeClient(error=err), PROFILE, U.mapping, U.fund_returns, ORDER)
