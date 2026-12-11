"""Database creation, persistence across restarts, backup and restore."""
import sqlite3
from decimal import Decimal

import pytest

from database.db_manager import DatabaseError, DatabaseManager
from database.schema import REQUIRED_TABLES
from services.finance_service import FinanceService
from services.group_service import GroupService
from services.settlement_service import SettlementService


def test_first_launch_creates_schema(tmp_path):
    path = tmp_path / "sub" / "finance.db"
    db = DatabaseManager(path)
    names = {r[0] for r in db.query("SELECT name FROM sqlite_master WHERE type='table'")}
    assert set(REQUIRED_TABLES) <= names
    assert db.scalar("SELECT COUNT(*) FROM categories") == 15
    assert db.scalar("SELECT COUNT(*) FROM members WHERE user_id IS NOT NULL") == 1
    assert db.scalar("PRAGMA foreign_keys") == 1
    db.close()
    assert path.exists()


def test_data_survives_restart(tmp_path):
    path = tmp_path / "finance.db"
    db = DatabaseManager(path)
    fin, grp = FinanceService(db), GroupService(db)
    food = fin.find_category("Food & Drinks", "expense").id
    fin.add_transaction("Lunch", "85.50", "2026-11-02", food, "expense", "Cash")
    me = grp.self_member().id
    friend = grp.add_member("Karim")
    gid = grp.create_group("Flat", "", [me, friend])
    grp.add_shared_expense(gid, "Internet", "550", "2026-11-03", me, [me, friend], food)
    db.close()

    db2 = DatabaseManager(path)   # re-open, as after an application restart
    fin2 = FinanceService(db2)
    assert fin2.totals().expenses == Decimal("85.50")
    assert db2.scalar("SELECT COUNT(*) FROM categories") == 15   # defaults not duplicated
    nets = {b.member.name: b.net for b in SettlementService(db2).balances(gid)}
    assert nets == {"Me": Decimal("275.00"), "Karim": Decimal("-275.00")}
    db2.close()


def test_backup_and_restore_roundtrip(tmp_path):
    db = DatabaseManager(tmp_path / "live.db")
    fin = FinanceService(db)
    other = fin.find_category("Other", "expense").id
    fin.add_transaction("Before backup", "10", "2026-11-01", other, "expense", "Cash")
    backup = tmp_path / "backup.db"
    db.backup_to(backup)
    fin.add_transaction("After backup", "20", "2026-11-02", other, "expense", "Cash")
    assert fin.totals().count == 2
    db.restore_from(backup)
    assert [t.description for t in fin.list_transactions()] == ["Before backup"]
    db.close()


def test_restore_rejects_invalid_files(tmp_path):
    db = DatabaseManager(tmp_path / "live.db")
    junk = tmp_path / "junk.db"
    junk.write_text("definitely not sqlite")
    with pytest.raises(DatabaseError):
        db.restore_from(junk)
    empty = tmp_path / "empty.db"
    sqlite3.connect(empty).execute("CREATE TABLE x (a)").connection.close()
    with pytest.raises(DatabaseError, match="missing tables"):
        db.restore_from(empty)
    db.close()


def test_failed_multi_step_write_rolls_back(db):
    fin = FinanceService(db)
    other = fin.find_category("Other", "expense").id
    with pytest.raises(RuntimeError):
        with db.transaction():
            fin.add_transaction("Half-done", "10", "2026-11-01", other, "expense", "Cash")
            raise RuntimeError("crash in the middle")
    assert fin.totals().count == 0
