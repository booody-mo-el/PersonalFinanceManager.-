"""Groups, members and shared-expense registration rules."""
from decimal import Decimal

import pytest

from services.money import ValidationError


def test_shared_expense_split_methods_are_stored(groups, four_friends, cat):
    gid, ids = four_friends
    a, m, al, o = ids["Ahmed"], ids["Mohamed"], ids["Ali"], ids["Omar"]
    groups.add_shared_expense(gid, "Equal", "100", "2026-11-01", a, [a, m, al], cat("Food & Drinks"))
    groups.add_shared_expense(gid, "Custom", "100", "2026-11-02", m, [a, m], cat("Food & Drinks"), "custom",
                              {a: "70", m: "30"})
    groups.add_shared_expense(gid, "Pct", "200", "2026-11-03", o, [al, o], cat("Travel"), "percentage",
                              {al: "25", o: "75"})
    exps = {e.description: e for e in groups.list_shared_expenses(gid)}
    assert sorted(p.share for p in exps["Equal"].participants) == [Decimal("33.33"), Decimal("33.33"),
                                                                     Decimal("33.34")]
    assert {p.member_name: p.share for p in exps["Custom"].participants} == {"Ahmed": Decimal("70.00"),
                                                                              "Mohamed": Decimal("30.00")}
    pct = {p.member_name: (p.share, p.percentage) for p in exps["Pct"].participants}
    assert pct == {"Ali": (Decimal("50.00"), Decimal("25")), "Omar": (Decimal("150.00"), Decimal("75"))}
    assert groups.group_total(gid) == Decimal("400.00")


def test_invalid_split_is_not_saved(groups, four_friends, cat):
    gid, ids = four_friends
    with pytest.raises(ValidationError):
        groups.add_shared_expense(gid, "Bad", "100", "2026-11-01", ids["Ahmed"], [ids["Ahmed"], ids["Ali"]],
                                  cat("Food & Drinks"), "custom", {ids["Ahmed"]: "50", ids["Ali"]: "40"})
    assert groups.list_shared_expenses(gid) == []


def test_payer_and_participants_must_be_members(groups, four_friends, cat):
    gid, ids = four_friends
    outsider = groups.add_member("Outsider")
    with pytest.raises(ValidationError, match="payer"):
        groups.add_shared_expense(gid, "x", "10", "2026-11-01", outsider, [ids["Ali"]], cat("Other"))
    with pytest.raises(ValidationError, match="participant"):
        groups.add_shared_expense(gid, "x", "10", "2026-11-01", ids["Ali"], [ids["Ali"], outsider], cat("Other"))
    with pytest.raises(ValidationError, match="expense category"):
        groups.add_shared_expense(gid, "x", "10", "2026-11-01", ids["Ali"], [ids["Ali"]], cat("Salary", "income"))


def test_update_shared_expense_recomputes_shares(groups, settlements, four_friends, cat):
    gid, ids = four_friends
    eid = groups.add_shared_expense(gid, "Dinner", "400", "2026-11-01", ids["Ahmed"], list(ids.values()),
                                    cat("Food & Drinks"))
    groups.update_shared_expense(eid, gid, "Dinner", "300", "2026-11-01", ids["Ahmed"], [ids["Ahmed"], ids["Omar"]],
                                 cat("Food & Drinks"), "percentage", {ids["Ahmed"]: "50", ids["Omar"]: "50"})
    nets = {b.member.name: b.net for b in settlements.balances(gid)}
    assert nets == {"Ahmed": Decimal("150.00"), "Mohamed": Decimal("0"), "Ali": Decimal("0"),
                    "Omar": Decimal("-150.00")}


def test_member_removal_rules(groups, four_friends, cat):
    gid, ids = four_friends
    groups.add_shared_expense(gid, "Snacks", "40", "2026-11-01", ids["Ahmed"], [ids["Ahmed"], ids["Ali"]], cat("Other"))
    with pytest.raises(ValidationError):
        groups.remove_group_member(gid, ids["Ali"])         # has activity
    groups.remove_group_member(gid, ids["Omar"])            # no activity -> allowed
    assert not groups.is_group_member(gid, ids["Omar"])
    with pytest.raises(ValidationError, match="still belongs"):
        groups.delete_member(ids["Ali"])
    groups.delete_member(ids["Omar"])
    assert groups.get_member(ids["Omar"]) is None
    with pytest.raises(ValidationError, match="own profile"):
        groups.delete_member(groups.self_member().id)


def test_group_and_member_validation(groups):
    with pytest.raises(ValidationError):
        groups.create_group("  ")
    groups.create_group("Trip")
    with pytest.raises(ValidationError, match="already exists"):
        groups.create_group("trip")
    groups.add_member("Sara", "+20 100 000 0000", "sara@example.com")
    with pytest.raises(ValidationError):
        groups.add_member("sara")
    with pytest.raises(ValidationError, match="Email"):
        groups.add_member("Nour", email="not-an-email")
    with pytest.raises(ValidationError, match="Phone"):
        groups.add_member("Nour", phone="call me")


def test_delete_group_cascades(db, groups, settlements, four_friends, cat):
    gid, ids = four_friends
    groups.add_shared_expense(gid, "Dinner", "400", "2026-11-01", ids["Ahmed"], list(ids.values()), cat("Other"))
    settlements.record_settlement(gid, ids["Omar"], ids["Ahmed"], "100")
    groups.delete_group(gid)
    for table in ("shared_expenses", "expense_participants", "settlements", "group_members"):
        assert db.scalar(f"SELECT COUNT(*) FROM {table}") == 0
