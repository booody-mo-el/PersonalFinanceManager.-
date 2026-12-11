"""Equal / custom / percentage splitting, cent-exact."""
from decimal import Decimal

import pytest

from services.money import ValidationError
from services.expense_splitter import SplitError, split_custom, split_equal, split_expense, split_percentage

D = Decimal


def test_equal_split_even():
    assert split_equal("1200", [1, 2, 3, 4]) == {i: D("300.00") for i in (1, 2, 3, 4)}


def test_equal_split_distributes_leftover_cents():
    shares = split_equal("100", [1, 2, 3])
    assert list(shares.values()) == [D("33.34"), D("33.33"), D("33.33")]
    assert sum(shares.values()) == D("100.00")


@pytest.mark.parametrize("total,n", [("0.01", 3), ("999.99", 7), ("1", 6), ("12345.67", 11)])
def test_equal_split_always_sums_to_total(total, n):
    shares = split_equal(total, list(range(n)))
    assert sum(shares.values()) == D(total)
    assert max(shares.values()) - min(shares.values()) <= D("0.01")


def test_custom_split_valid():
    assert split_custom("1200", {1: "600", 2: "400", 3: "200", 4: "0"}) == {
        1: D("600.00"), 2: D("400.00"), 3: D("200.00"), 4: D("0.00")}


@pytest.mark.parametrize("amounts,msg", [
    ({1: "600", 2: "400"}, "left to assign"),
    ({1: "1000", 2: "400"}, "over the total"),
    ({1: "-100", 2: "1300"}, "negative"),
    ({1: "abc", 2: "1200"}, "valid number"),
])
def test_custom_split_must_match_total(amounts, msg):
    with pytest.raises(ValidationError, match=msg):
        split_custom("1200", amounts)


def test_percentage_split_valid():
    assert split_percentage("1000", {1: "50", 2: "30", 3: "20"}) == {1: D("500.00"), 2: D("300.00"), 3: D("200.00")}


def test_percentage_split_rounding_sums_exactly():
    shares = split_percentage("100", {1: "33.33", 2: "33.33", 3: "33.34"})
    assert sum(shares.values()) == D("100.00")
    shares = split_percentage("10.01", {1: "50", 2: "50"})
    assert sum(shares.values()) == D("10.01") and set(shares.values()) == {D("5.01"), D("5.00")}


@pytest.mark.parametrize("pcts", [{1: "50", 2: "40"}, {1: "60", 2: "60"}, {1: "-10", 2: "110"},
                                  {1: "101", 2: "-1"}, {1: "33.333", 2: "66.667"}, {1: "x", 2: "100"}])
def test_percentage_split_rejects_invalid(pcts):
    with pytest.raises(SplitError):
        split_percentage("100", pcts)


def test_dispatcher_and_participant_rules():
    assert split_expense("equal", "90", [5, 6, 7]) == {5: D("30.00"), 6: D("30.00"), 7: D("30.00")}
    assert split_expense("custom", "90", [5, 6], {5: "40", 6: "50", 7: "999"}) == {5: D("40.00"), 6: D("50.00")}
    with pytest.raises(SplitError, match="at least one"):
        split_expense("equal", "90", [])
    with pytest.raises(SplitError, match="more than once"):
        split_equal("90", [1, 1])
    with pytest.raises(SplitError, match="every participating"):
        split_expense("percentage", "90", [1, 2], {1: "100"})
    with pytest.raises(SplitError, match="left to assign"):
        split_custom("10", {1: "0", 2: "0"})
