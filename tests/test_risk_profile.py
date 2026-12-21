import pytest

from portfolio.risk_profile import (
    LOSS_LIMIT,
    PROFILE_MIX,
    PROFILES,
    QUESTIONS,
    allocate,
    level_of,
    score_profile,
)

CATS = {"Equity": ["e1", "e2"], "Fixed Income": ["f1"], "Alternatives": ["p1", "p2", "liq"]}
ILLIQUID = frozenset({"p1", "p2"})


def answers(capacity: int, tolerance: int, **overrides) -> dict[str, int]:
    """Every capacity question answered with option `capacity` and every tolerance one with `tolerance` (0-based)."""
    a = {q.key: capacity if q.dimension == "capacity" else tolerance for q in QUESTIONS}
    return {**a, **overrides}


def test_questionnaire_shape():
    assert len(QUESTIONS) == 10
    assert {q.dimension for q in QUESTIONS} == {"capacity", "tolerance"}
    assert all(len(q.options) == 5 for q in QUESTIONS)
    assert list(PROFILE_MIX) == PROFILES
    assert all(sum(m.values()) == 100 for m in PROFILE_MIX.values())


@pytest.mark.parametrize("score, level", [(1.0, 1), (1.8, 1), (2.0, 2), (2.6, 2), (3.0, 3), (3.4, 3),
                                          (3.6, 4), (4.2, 4), (4.4, 5), (5.0, 5)])
def test_level_bounds(score, level):
    assert level_of(score) == level


@pytest.mark.parametrize("option", range(5))
def test_consistent_answers_give_matching_profile(option):
    rp = score_profile(answers(option, option), CATS, ILLIQUID)
    assert rp.profile == PROFILES[option]
    assert rp.capacity_profile == rp.tolerance_profile == rp.profile
    assert rp.category_mix == PROFILE_MIX[rp.profile]
    assert sum(rp.weights.values()) == 100


def test_lower_of_ability_and_willingness_wins():
    willing_not_able = score_profile(answers(2, 4), CATS)
    assert (willing_not_able.capacity_profile, willing_not_able.tolerance_profile) == ("Balanced", "Aggressive")
    assert willing_not_able.profile == "Balanced"
    assert "willing to take more risk" in willing_not_able.reasons[0]

    able_not_willing = score_profile(answers(4, 1), CATS)
    assert able_not_willing.profile == "Moderately conservative"
    assert "comfortable with" in able_not_willing.reasons[0]


def test_short_horizon_caps_profile():
    # Everything else says Aggressive, but the money is needed within 3 years.
    rp = score_profile(answers(4, 4, horizon=0), CATS, ILLIQUID)
    assert rp.capacity_profile == "Growth"  # ability answers 1, 5, 5, 5, 5 average 4.2
    assert rp.profile == "Conservative"
    assert any("caps the profile at Conservative" in r for r in rp.reasons)
    assert score_profile(answers(4, 4, horizon=1), CATS).profile == "Moderately conservative"


def test_liquidity_needs_exclude_private_funds():
    rp = score_profile(answers(3, 3, withdrawals=0), CATS, ILLIQUID)
    assert rp.illiquid_excluded
    assert rp.weights["p1"] == rp.weights["p2"] == 0
    assert rp.weights["liq"] == rp.category_mix["Alternatives"]
    assert sum(rp.weights.values()) == 100
    # Without liquidity needs the private funds keep their share.
    rp = score_profile(answers(3, 3), CATS, ILLIQUID)
    assert not rp.illiquid_excluded and rp.weights["p1"] > 0


def test_loss_limit_follows_answer():
    for i in range(5):
        assert score_profile(answers(2, 2, max_loss=i), CATS).loss_limit == LOSS_LIMIT[i + 1]
    assert LOSS_LIMIT[5] is None


def test_unanswered_or_invalid_answers_raise():
    a = answers(2, 2)
    del a["goal"]
    with pytest.raises(ValueError, match="goal"):
        score_profile(a, CATS)
    with pytest.raises(ValueError, match="out of range"):
        score_profile(answers(2, 2, goal=7), CATS)


def test_allocate_whole_numbers_and_orphaned_category():
    w = allocate({"Equity": 45, "Fixed Income": 25, "Alternatives": 30}, CATS)
    assert w == {"e1": 23, "e2": 22, "f1": 25, "p1": 10, "p2": 10, "liq": 10}
    # A category with every fund excluded hands its share to the remaining funds, keeping the total at 100.
    w = allocate({"Equity": 50, "Fixed Income": 0, "Alternatives": 50}, {"Equity": ["e1"], "Alternatives": ["p1"]},
                 {"p1"})
    assert w == {"e1": 100, "p1": 0}
    with pytest.raises(ValueError):
        allocate({"Equity": 100}, {"Equity": ["e1"]}, {"e1"})
