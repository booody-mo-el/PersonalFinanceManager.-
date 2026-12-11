"""Thin, safe wrapper around ``sqlite3``.

* Creates the database file and all tables automatically on first launch.
* Enforces foreign keys on every connection.
* Only exposes parameterized query helpers (no string-built SQL from user input).
* Converts low-level sqlite errors into ``DatabaseError`` with readable messages.
* Supports atomic multi-statement work via ``with db.transaction():``.
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterable, Iterator, Sequence

from database.schema import DEFAULT_CATEGORIES, REQUIRED_TABLES, SCHEMA_SQL, SCHEMA_VERSION


class DatabaseError(Exception):
    """User-presentable database failure."""


def _friendly(exc: sqlite3.Error) -> str:
    msg = str(exc)
    if "UNIQUE" in msg:
        return "A record with the same name already exists."
    if "FOREIGN KEY" in msg:
        return "This record is linked to other data and cannot be changed or removed."
    if "CHECK" in msg:
        return "The data violates a validation rule and was rejected."
    if "NOT NULL" in msg:
        return "A required field is missing."
    return f"Database error: {msg}"


class DatabaseManager:
    def __init__(self, path: str | Path):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        try:
            self.conn = sqlite3.connect(self.path)
        except sqlite3.Error as exc:
            raise DatabaseError(f"Cannot open database: {exc}") from exc
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self._depth = 0  # nesting level of transaction() blocks
        self.initialize()

    # ------------------------------------------------------------------ setup
    def initialize(self) -> None:
        """Create tables (idempotent) and seed default user + categories."""
        try:
            self.conn.executescript(SCHEMA_SQL)
            if self.conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
                self.conn.execute("INSERT INTO users (name) VALUES ('Me')")
            if self.conn.execute("SELECT COUNT(*) FROM categories").fetchone()[0] == 0:
                self.conn.executemany(
                    "INSERT INTO categories (name, kind, color, icon, is_default) VALUES (?, ?, ?, ?, 1)",
                    DEFAULT_CATEGORIES,
                )
            if self.conn.execute("SELECT COUNT(*) FROM members WHERE user_id IS NOT NULL").fetchone()[0] == 0:
                user_id = self.conn.execute("SELECT MIN(id) FROM users").fetchone()[0]
                name = self.conn.execute("SELECT name FROM users WHERE id=?", (user_id,)).fetchone()[0]
                if self.conn.execute("SELECT 1 FROM members WHERE name = ?", (name,)).fetchone():
                    name = f"{name} (me)"
                self.conn.execute("INSERT INTO members (name, user_id) VALUES (?, ?)", (name, user_id))
            self.conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            self.conn.commit()
        except sqlite3.Error as exc:
            self.conn.rollback()
            raise DatabaseError(f"Failed to initialise database: {exc}") from exc

    # ---------------------------------------------------------------- queries
    @contextmanager
    def transaction(self) -> Iterator[None]:
        """Group several writes so they all succeed or all roll back."""
        self._depth += 1
        try:
            yield
        except Exception:
            if self._depth == 1:
                self.conn.rollback()
            raise
        else:
            if self._depth == 1:
                self.conn.commit()
        finally:
            self._depth -= 1

    def execute(self, sql: str, params: Sequence = ()) -> sqlite3.Cursor:
        try:
            cur = self.conn.execute(sql, tuple(params))
            if self._depth == 0:
                self.conn.commit()
            return cur
        except sqlite3.Error as exc:
            if self._depth == 0:
                self.conn.rollback()
            raise DatabaseError(_friendly(exc)) from exc

    def executemany(self, sql: str, rows: Iterable[Sequence]) -> None:
        try:
            self.conn.executemany(sql, rows)
            if self._depth == 0:
                self.conn.commit()
        except sqlite3.Error as exc:
            if self._depth == 0:
                self.conn.rollback()
            raise DatabaseError(_friendly(exc)) from exc

    def query(self, sql: str, params: Sequence = ()) -> list[sqlite3.Row]:
        try:
            return self.conn.execute(sql, tuple(params)).fetchall()
        except sqlite3.Error as exc:
            raise DatabaseError(_friendly(exc)) from exc

    def query_one(self, sql: str, params: Sequence = ()) -> sqlite3.Row | None:
        try:
            return self.conn.execute(sql, tuple(params)).fetchone()
        except sqlite3.Error as exc:
            raise DatabaseError(_friendly(exc)) from exc

    def scalar(self, sql: str, params: Sequence = (), default=None):
        row = self.query_one(sql, params)
        return default if row is None or row[0] is None else row[0]

    # ------------------------------------------------------- backup / restore
    def backup_to(self, target: str | Path) -> None:
        """Hot-copy the live database to ``target`` using SQLite's backup API."""
        try:
            dest = sqlite3.connect(str(target))
            with dest:
                self.conn.backup(dest)
            dest.close()
        except sqlite3.Error as exc:
            raise DatabaseError(f"Backup failed: {exc}") from exc

    @staticmethod
    def validate_backup(source: str | Path) -> None:
        """Make sure ``source`` is a SQLite file containing every required table."""
        try:
            src = sqlite3.connect(f"file:{Path(source).as_posix()}?mode=ro", uri=True)
            try:
                names = {r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                ok = src.execute("PRAGMA integrity_check").fetchone()[0]
            finally:
                src.close()
        except sqlite3.Error as exc:
            raise DatabaseError(f"Not a valid backup file: {exc}") from exc
        missing = [t for t in REQUIRED_TABLES if t not in names]
        if missing:
            raise DatabaseError("Backup is missing tables: " + ", ".join(missing))
        if ok != "ok":
            raise DatabaseError("Backup file is corrupted (integrity check failed).")

    def restore_from(self, source: str | Path) -> None:
        """Replace the live database contents with a validated backup."""
        self.validate_backup(source)
        try:
            src = sqlite3.connect(str(source))
            with src:
                src.backup(self.conn)
            src.close()
            self.conn.execute("PRAGMA foreign_keys = ON")
            self.initialize()  # bring older backups up to date
        except sqlite3.Error as exc:
            raise DatabaseError(f"Restore failed: {exc}") from exc

    def close(self) -> None:
        try:
            self.conn.close()
        except sqlite3.Error:
            pass
