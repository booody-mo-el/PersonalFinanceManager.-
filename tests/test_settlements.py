"""Member balances, minimum-transfer settlement and settlement recording."""
import itertools
import random
from decimal import Decimal

import pytest

from services.money import ValidationError
from services.settlement_service import _greedy, minimize_transfers

D = Decimal


def apply(balances, transfers):
    out = dict(balances)
    for t in transfers:
        out[t.from_id] += t.amount
        out[t.to_id] -= t.amount
    return out


def test_spec_example_balances(groups, settlements, four_friends, cat):
    """Ahmed 600, Mohamed 400, Ali 200, Omar 0 of a 1,200 EGP activity; share 300 each."""
    gid, ids = four_friends
    everyone = list(ids.values())
    groups.add_shared_expense(gid, "Track booking", "600", "2026-11-20", ids["Ahmed"], everyone, cat("Entertainment"))
    groups.add_shared_expense(gid, "Lunch", "400", "2026-11-20", ids["Mohamed"], everyone, cat("Food & Drinks"))
    groups.add_shared_expense(gid, "Fuel", "200", "2026-11-20", ids["Ali"], everyone, cat("Transportation"))
    by_name = {b.member.name: b for b in settlements.balances(gid)}
    assert {n: b.paid for n, b in by_name.items()} == {"Ahmed": D("600"), "Mohamed": D("400"), "Ali": D("200"),
                                                       "Omar": D("0")}
    assert all(b.share == D("300.00") for b in by_name.values())
    assert {n: b.net for n, b in by_name.items()} == {"Ahmed": D("300"), "Mohamed": D("100"), "Ali": D("-100"),
                                                      "Omar": D("-300")}
    assert by_name["Omar"].owes == D("300") and by_name["Ahmed"].should_receive == D("300")
    plan = {(t.from_name, t.to_name, t.amount) for t in settlements.suggestions(gid)}
    assert plan == {("Omar", "Ahmed", D("300.00")), ("Ali", "Mohamed", D("100.00"))}


def test_minimize_finds_fewest_transfers():
    # Two independent zero-sum pairs + one triple -> 7 members, optimum = 7 - 3 = 4
    bal = {1: D(5), 2: D(5), 3: D(-5), 4: D(-3), 5: D(-2), 6: D(7), 7: D(-7)}
    plan = minimize_transfers(bal)
    assert len(plan) == 4
    assert all(v == 0 for v in apply(bal, plan).values())
    # Greedy alone needs more transfers on this input
    items = [(k, int(v * 100)) for k, v in bal.items()]
    assert len(_greedy(items)) >= len(plan)


def _brute_force_min(bal):
    """Exhaustive optimum: n - (max number of disjoint zero-sum subsets)."""
    items = [k for k, v in bal.items() if v != 0]
    best = 0

    def search(remaining, count):
        nonlocal best
        if not remaining:
            best = max(best, count)
            return
        first = remaining[0]
        rest = remaining[1:]
        for r in range(0, len(rest) + 1):
            for combo in itertools.combinations(rest, r):
                group = (first, *combo)
                if sum(bal[k] for k in group) == 0:
                    search([x for x in rest if x not in combo], count + 1)
    search(items, 0)
    return len(items) - best


@pytest.mark.parametrize("seed", range(25))
def test_minimize_matches_brute_force_on_random_groups(seed):
    rnd = random.Random(seed)
    n = rnd.randint(2, 7)
    vals = [D(rnd.choice([-300, -200, -100, -50, 50, 100, 150, 200, 300])) for _ in range(n - 1)]
    vals.append(-sum(vals))
    bal = dict(enumerate(vals))
    plan = minimize_transfers(bal)
    assert all(v == 0 for v in apply(bal, plan).values())
    assert all(t.amount > 0 and t.from_id != t.to_id for t in plan)
    assert len(plan) == _brute_force_min(bal)


def test_minimize_rejects_inconsistent_balances():
    with pytest.raises(ValidationError):
        minimize_transfers({1: D(10), 2: D(-5)})


def test_settlement_updates_balances_and_can_be_undone(groups, settlements, four_friends, cat):
    gid, ids = four_friends
    groups.add_shared_expense(gid, "Dinner", "1200", "2026-11-20", ids["Ahmed"], list(ids.values()), cat("Food & Drinks"))
    sid = settlements.record_settlement(gid, ids["Omar"], ids["Ahmed"], "300", "2026-11-21", "InstaPay")
    by = {b.member.name: b for b in settlements.balances(gid)}
    assert by["Omar"].net == D("0.00") and by["Ahmed"].net == D("600.00")
    assert len(settlements.suggestions(gid)) == 2
    settlements.delete_settlement(sid)
    assert {b.member.name: b.net for b in settlements.balances(gid)}["Omar"] == D("-300.00")


def test_partial_settlements_then_fully_settled(groups, settlements, four_friends, cat):
    gid, ids = four_friends
    groups.add_shared_expense(gid, "Hotel", "1000", "2026-11-20", ids["Ali"], [ids["Ali"], ids["Omar"]], cat("Travel"))
    settlements.record_settlement(gid, ids["Omar"], ids["Ali"], "200")
    settlements.record_settlement(gid, ids["Omar"], ids["Ali"], "300")
    assert settlements.suggestions(gid) == []
    assert settlements.outstanding_total(gid) == D("0")


def test_settlement_validation(groups, settlements, four_friends, cat):
    gid, ids = four_friends
    groups.add_shared_expense(gid, "Dinner", "1200", "2026-11-20", ids["Ahmed"], list(ids.values()), cat("Food & Drinks"))
    with pytest.raises(ValidationError, match="exceeds the outstanding debt"):
        settlements.record_settlement(gid, ids["Omar"], ids["Ahmed"], "300.01")
    with pytest.raises(ValidationError, match="does not owe"):
        settlements.record_settlement(gid, ids["Ahmed"], ids["Omar"], "10")
    with pytest.raises(ValidationError, match="themselves"):
        settlements.record_settlement(gid, ids["Omar"], ids["Omar"], "10")
    with pytest.raises(ValidationError):
        settlements.record_settlement(gid, ids["Omar"], ids["Ahmed"], "-5")
    outsider = groups.add_member("Stranger")
    with pytest.raises(ValidationError, match="belong"):
        settlements.record_settlement(gid, outsider, ids["Ahmed"], "10")


def test_self_net_balance_across_groups(groups, settlements, cat):
    me = groups.self_member().id
    a = groups.add_member("A")
    g1 = groups.create_group("G1", "", [me, a])
    g2 = groups.create_group("G2", "", [me, a])
    groups.add_shared_expense(g1, "Taxi", "100", "2026-11-01", me, [me, a], cat("Transportation"))
    groups.add_shared_expense(g2, "Pizza", "300", "2026-11-01", a, [me, a], cat("Food & Drinks"))
    assert settlements.self_net_balance() == D("50.00") - D("150.00")
