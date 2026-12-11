"""Groups, friends/members and shared-expense registration."""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal

from database.db_manager import DatabaseManager
from models.group import Group, Participant, SharedExpense
from models.member import Member
from services.expense_splitter import split_expense
from services.money import ZERO, ValidationError, from_cents, to_cents, to_decimal
from services.validators import parse_date, require_choice, require_text

from config import SPLIT_METHODS


class GroupService:
    def __init__(self, db: DatabaseManager):
        self.db = db

    # =============================================================== members
    def list_members(self) -> list[Member]:
        rows = self.db.query("SELECT * FROM members ORDER BY user_id IS NULL, name COLLATE NOCASE")
        return [Member.from_row(r) for r in rows]

    def get_member(self, member_id: int) -> Member | None:
        row = self.db.query_one("SELECT * FROM members WHERE id=?", (member_id,))
        return Member.from_row(row) if row else None

    def self_member(self) -> Member | None:
        row = self.db.query_one("SELECT * FROM members WHERE user_id IS NOT NULL")
        return Member.from_row(row) if row else None

    def _check_member_fields(self, name, phone, email, member_id=None):
        name = require_text(name, "Name", 60)
        phone = (phone or "").strip()
        email = (email or "").strip()
        if phone and not all(ch.isdigit() or ch in "+-() " for ch in phone):
            raise ValidationError("Phone may only contain digits, spaces and + - ( ).")
        if email and ("@" not in email or "." not in email.split("@")[-1]):
            raise ValidationError("Email address looks invalid.")
        clash = self.db.scalar("SELECT id FROM members WHERE name=? COLLATE NOCASE", (name,))
        if clash and clash != member_id:
            raise ValidationError(f"A member named '{name}' already exists.")
        return name, phone, email

    def add_member(self, name, phone="", email="") -> int:
        name, phone, email = self._check_member_fields(name, phone, email)
        return self.db.execute("INSERT INTO members (name, phone, email) VALUES (?, ?, ?)",
                               (name, phone, email)).lastrowid

    def update_member(self, member_id, name, phone="", email="") -> None:
        if not self.get_member(member_id):
            raise ValidationError("Member not found.")
        name, phone, email = self._check_member_fields(name, phone, email, member_id)
        with self.db.transaction():
            self.db.execute("UPDATE members SET name=?, phone=?, email=? WHERE id=?", (name, phone, email, member_id))
            uid = self.db.scalar("SELECT user_id FROM members WHERE id=?", (member_id,))
            if uid is not None:  # keep the owner's profile name in sync
                self.db.execute("UPDATE users SET name=? WHERE id=?", (name, uid))

    def delete_member(self, member_id: int) -> None:
        member = self.get_member(member_id)
        if not member:
            raise ValidationError("Member not found.")
        if member.is_self:
            raise ValidationError("You cannot delete your own profile.")
        groups = self.db.scalar("SELECT COUNT(*) FROM group_members WHERE member_id=?", (member_id,), 0)
        if groups:
            raise ValidationError(f"{member.name} still belongs to {groups} group(s). Remove them from the groups first.")
        self.db.execute("DELETE FROM members WHERE id=?", (member_id,))

    def member_groups(self, member_id: int) -> list[Group]:
        rows = self.db.query("SELECT g.* FROM expense_groups g JOIN group_members gm ON gm.group_id=g.id "
                             "WHERE gm.member_id=? ORDER BY g.name", (member_id,))
        return [Group(r["id"], r["name"], r["description"], r["created_at"]) for r in rows]

    # ================================================================ groups
    def list_groups(self) -> list[Group]:
        rows = self.db.query("SELECT g.*, (SELECT COUNT(*) FROM group_members gm WHERE gm.group_id=g.id) AS n "
                             "FROM expense_groups g ORDER BY g.created_at DESC, g.id DESC")
        return [Group(r["id"], r["name"], r["description"], r["created_at"], r["n"]) for r in rows]

    def get_group(self, group_id: int) -> Group | None:
        r = self.db.query_one("SELECT g.*, (SELECT COUNT(*) FROM group_members gm WHERE gm.group_id=g.id) AS n "
                              "FROM expense_groups g WHERE g.id=?", (group_id,))
        return Group(r["id"], r["name"], r["description"], r["created_at"], r["n"]) if r else None

    def create_group(self, name, description="", member_ids=()) -> int:
        name = require_text(name, "Group name", 60)
        if self.db.scalar("SELECT id FROM expense_groups WHERE name=? COLLATE NOCASE", (name,)):
            raise ValidationError(f"A group named '{name}' already exists.")
        with self.db.transaction():
            gid = self.db.execute("INSERT INTO expense_groups (name, description) VALUES (?, ?)",
                                  (name, (description or "").strip()[:200])).lastrowid
            for mid in member_ids:
                self.add_group_member(gid, mid)
        return gid

    def update_group(self, group_id, name, description="") -> None:
        name = require_text(name, "Group name", 60)
        clash = self.db.scalar("SELECT id FROM expense_groups WHERE name=? COLLATE NOCASE", (name,))
        if clash and clash != group_id:
            raise ValidationError(f"A group named '{name}' already exists.")
        self.db.execute("UPDATE expense_groups SET name=?, description=? WHERE id=?",
                        (name, (description or "").strip()[:200], group_id))

    def delete_group(self, group_id: int) -> None:
        """Deletes the group with its expenses and settlements (cascade)."""
        self.db.execute("DELETE FROM expense_groups WHERE id=?", (group_id,))

    def is_group_member(self, group_id: int, member_id: int) -> bool:
        return bool(self.db.scalar("SELECT 1 FROM group_members WHERE group_id=? AND member_id=?",
                                   (group_id, member_id)))

    def add_group_member(self, group_id: int, member_id: int) -> None:
        if not self.get_member(member_id):
            raise ValidationError("Member not found.")
        if self.is_group_member(group_id, member_id):
            return
        self.db.execute("INSERT INTO group_members (group_id, member_id) VALUES (?, ?)", (group_id, member_id))

    def member_activity(self, group_id: int, member_id: int) -> int:
        return self.db.scalar(
            "SELECT (SELECT COUNT(*) FROM shared_expenses WHERE group_id=? AND paid_by=?)"
            " + (SELECT COUNT(*) FROM expense_participants p JOIN shared_expenses e ON e.id=p.expense_id"
            "    WHERE e.group_id=? AND p.member_id=?)"
            " + (SELECT COUNT(*) FROM settlements WHERE group_id=? AND (from_member=? OR to_member=?))",
            (group_id, member_id, group_id, member_id, group_id, member_id, member_id), 0)

    def remove_group_member(self, group_id: int, member_id: int) -> None:
        """Only members with no expenses / settlements in the group can leave it."""
        activity = self.member_activity(group_id, member_id)
        if activity:
            raise ValidationError("This member is part of recorded expenses or settlements in the group "
                                  "and cannot be removed without corrupting its balances.")
        self.db.execute("DELETE FROM group_members WHERE group_id=? AND member_id=?", (group_id, member_id))

    # ======================================================= shared expenses
    def _validate_expense(self, group_id, description, amount, date, paid_by, participant_ids,
                          category_id, split_method, split_values):
        if not self.get_group(group_id):
            raise ValidationError("Please choose a group.")
        description = require_text(description, "Description", 120)
        amount = to_decimal(amount, "Total amount")
        date = parse_date(date)
        split_method = require_choice(split_method, SPLIT_METHODS, "Split method")
        if paid_by is None or not self.is_group_member(group_id, paid_by):
            raise ValidationError("The payer must be a member of the group.")
        participant_ids = list(participant_ids)
        for mid in participant_ids:
            if not self.is_group_member(group_id, mid):
                raise ValidationError("Every participant must be a member of the group.")
        kind = self.db.scalar("SELECT kind FROM categories WHERE id=?", (category_id,))
        if kind != "expense":
            raise ValidationError("Please choose an expense category.")
        shares = split_expense(split_method, amount, participant_ids, split_values)
        return description, amount, date, split_method, shares

    def _write_participants(self, expense_id, shares, split_method, split_values):
        for mid, share in shares.items():
            pct = None
            if split_method == "percentage":
                pct = str(Decimal(str(split_values[mid]).strip().rstrip("%")))
            self.db.execute("INSERT INTO expense_participants (expense_id, member_id, share_cents, percentage) "
                            "VALUES (?, ?, ?, ?)", (expense_id, mid, to_cents(share), pct))

    def add_shared_expense(self, group_id, description, amount, date, paid_by, participant_ids, category_id,
                           split_method="equal", split_values=None, notes="") -> int:
        description, amount, date, split_method, shares = self._validate_expense(
            group_id, description, amount, date, paid_by, participant_ids, category_id, split_method, split_values)
        with self.db.transaction():
            eid = self.db.execute(
                "INSERT INTO shared_expenses (group_id, description, amount_cents, date, paid_by, category_id,"
                " split_method, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (group_id, description, to_cents(amount), date, paid_by, category_id, split_method,
                 (notes or "").strip()[:500])).lastrowid
            self._write_participants(eid, shares, split_method, split_values)
        return eid

    def update_shared_expense(self, expense_id, group_id, description, amount, date, paid_by, participant_ids,
                              category_id, split_method="equal", split_values=None, notes="") -> None:
        if not self.db.scalar("SELECT 1 FROM shared_expenses WHERE id=? AND group_id=?", (expense_id, group_id)):
            raise ValidationError("Shared expense not found.")
        description, amount, date, split_method, shares = self._validate_expense(
            group_id, description, amount, date, paid_by, participant_ids, category_id, split_method, split_values)
        with self.db.transaction():
            self.db.execute("UPDATE shared_expenses SET description=?, amount_cents=?, date=?, paid_by=?,"
                            " category_id=?, split_method=?, notes=? WHERE id=?",
                            (description, to_cents(amount), date, paid_by, category_id, split_method,
                             (notes or "").strip()[:500], expense_id))
            self.db.execute("DELETE FROM expense_participants WHERE expense_id=?", (expense_id,))
            self._write_participants(expense_id, shares, split_method, split_values)

    def delete_shared_expense(self, expense_id: int) -> None:
        self.db.execute("DELETE FROM shared_expenses WHERE id=?", (expense_id,))

    def list_shared_expenses(self, group_id: int) -> list[SharedExpense]:
        rows = self.db.query(
            "SELECT e.*, m.name AS payer, c.name AS cname FROM shared_expenses e "
            "JOIN members m ON m.id=e.paid_by JOIN categories c ON c.id=e.category_id "
            "WHERE e.group_id=? ORDER BY e.date DESC, e.id DESC", (group_id,))
        parts = defaultdict(list)
        for p in self.db.query(
                "SELECT p.*, m.name FROM expense_participants p JOIN members m ON m.id=p.member_id "
                "JOIN shared_expenses e ON e.id=p.expense_id WHERE e.group_id=? ORDER BY m.name", (group_id,)):
            pct = Decimal(p["percentage"]) if p["percentage"] is not None else None
            parts[p["expense_id"]].append(Participant(p["member_id"], p["name"], from_cents(p["share_cents"]), pct))
        return [SharedExpense(r["id"], r["group_id"], r["description"], from_cents(r["amount_cents"]), r["date"],
                              r["paid_by"], r["category_id"], r["split_method"], r["notes"], r["payer"], r["cname"],
                              parts[r["id"]]) for r in rows]

    def get_shared_expense(self, expense_id: int) -> SharedExpense | None:
        gid = self.db.scalar("SELECT group_id FROM shared_expenses WHERE id=?", (expense_id,))
        if gid is None:
            return None
        return next((e for e in self.list_shared_expenses(gid) if e.id == expense_id), None)

    # =============================================================== summary
    def group_total(self, group_id: int) -> Decimal:
        return from_cents(self.db.scalar("SELECT SUM(amount_cents) FROM shared_expenses WHERE group_id=?",
                                         (group_id,), 0))

    def group_category_totals(self, group_id: int) -> list[tuple[str, str, Decimal]]:
        rows = self.db.query("SELECT c.name, c.color, SUM(e.amount_cents) s FROM shared_expenses e "
                             "JOIN categories c ON c.id=e.category_id WHERE e.group_id=? GROUP BY c.id "
                             "ORDER BY s DESC", (group_id,))
        return [(r["name"], r["color"], from_cents(r["s"])) for r in rows]

    def all_groups_total(self) -> Decimal:
        return from_cents(self.db.scalar("SELECT SUM(amount_cents) FROM shared_expenses", default=0)) or ZERO
