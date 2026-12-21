import pytest

from portfolio.builder import (
    apply_edits,
    category_totals,
    equal_split,
    even_within_categories,
    from_categories,
    to_fractions,
    total_status,
)

CATS = {"Eq": ["a", "b", "c"], "FI": ["d"], "Alt": ["e", "f"]}
ORDER = ["a", "b", "c", "d", "e", "f"]


def test_equal_split_is_whole_numbers_with_exact_total():
    assert equal_split(3) == [34, 33, 33]
    assert equal_split(3, 20) == [7, 7, 6]
    assert sum(equal_split(7)) == 100 and equal_split(0) == []


def test_from_categories_and_totals_round_trip():
    w = from_categories({"Eq": 40, "FI": 20, "Alt": 40}, CATS)
    assert w == {"a": 14, "b": 13, "c": 13, "d": 20, "e": 20, "f": 20}
    assert category_totals(w, CATS) == {"Eq": 40, "FI": 20, "Alt": 40}
    assert from_categories({"Eq": 100}, CATS)["d"] == 0  # missing category -> 0


def test_even_within_categories_keeps_totals():
    w = {"a": 30, "b": 0, "c": 0, "d": 20, "e": 50, "f": 0}
    assert even_within_categories(w, CATS) == {"a": 10, "b": 10, "c": 10, "d": 20, "e": 25, "f": 25}


def test_apply_edits():
    w = {"s1": {f: 0 for f in ORDER}, "s2": {f: 10 for f in ORDER}}
    out = apply_edits(w, {0: {"s1": 15}, "3": {"s2": None, "Fund": "x"}, 5: {"s1": 250, "gone": 5}}, ORDER)
    assert out["s1"]["a"] == 15 and out["s1"]["f"] == 100  # clamped to 0–100
    assert out["s2"]["d"] == 0  # cleared cell -> 0
    assert "gone" not in out and w["s1"]["a"] == 0  # unknown columns ignored, input not mutated
    assert apply_edits(w, {1: {"s1": 12.6}}, ORDER)["s1"]["b"] == 13


@pytest.mark.parametrize("total,level", [(0, "error"), (85, "warning"), (110, "warning"), (100, "ok")])
def test_total_status(total, level):
    assert total_status(total)[0] == level


def test_to_fractions():
    assert to_fractions({"a": 30, "b": 10}).to_dict() == {"a": 0.75, "b": 0.25}  # off-100 totals are scaled
    assert to_fractions({"a": 0}).empty
