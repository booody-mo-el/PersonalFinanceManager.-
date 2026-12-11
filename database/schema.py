"""SQLite schema definition and default seed rows.

Money columns are INTEGER minor units (``*_cents``) — never REAL — so stored
balances are exact. CHECK constraints and foreign keys make the database itself
reject invalid records even if a bug slipped past the service layer.
"""

SCHEMA_VERSION = 1

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL CHECK (length(trim(name)) > 0),
    email       TEXT,
    created_at  TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS categories (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL COLLATE NOCASE,
    kind        TEXT    NOT NULL CHECK (kind IN ('income', 'expense')),
    color       TEXT    NOT NULL DEFAULT '#3987E5',
    icon        TEXT    NOT NULL DEFAULT '',
    is_default  INTEGER NOT NULL DEFAULT 0 CHECK (is_default IN (0, 1)),
    UNIQUE (name, kind)
);

CREATE TABLE IF NOT EXISTS transactions (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    description     TEXT    NOT NULL CHECK (length(trim(description)) > 0),
    amount_cents    INTEGER NOT NULL CHECK (amount_cents > 0),
    date            TEXT    NOT NULL CHECK (date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    category_id     INTEGER NOT NULL REFERENCES categories(id) ON DELETE RESTRICT,
    type            TEXT    NOT NULL CHECK (type IN ('income', 'expense')),
    payment_method  TEXT    NOT NULL CHECK (payment_method IN ('Cash', 'Bank Transfer', 'Credit/Debit Card', 'Other')),
    notes           TEXT    NOT NULL DEFAULT '',
    created_at      TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at      TEXT    NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_transactions_date ON transactions(date);
CREATE INDEX IF NOT EXISTS idx_transactions_category ON transactions(category_id);

-- category_id NULL means "overall monthly spending limit".
CREATE TABLE IF NOT EXISTS budgets (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    month        TEXT    NOT NULL CHECK (month GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]'),
    category_id  INTEGER REFERENCES categories(id) ON DELETE CASCADE,
    limit_cents  INTEGER NOT NULL CHECK (limit_cents > 0)
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_budget_category ON budgets(user_id, month, category_id)
    WHERE category_id IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS ux_budget_overall ON budgets(user_id, month)
    WHERE category_id IS NULL;

CREATE TABLE IF NOT EXISTS expense_groups (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    name         TEXT    NOT NULL UNIQUE COLLATE NOCASE CHECK (length(trim(name)) > 0),
    description  TEXT    NOT NULL DEFAULT '',
    created_at   TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- Friends / members are global so the same person can belong to many groups.
CREATE TABLE IF NOT EXISTS members (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL UNIQUE COLLATE NOCASE CHECK (length(trim(name)) > 0),
    phone       TEXT    NOT NULL DEFAULT '',
    email       TEXT    NOT NULL DEFAULT '',
    user_id     INTEGER UNIQUE REFERENCES users(id) ON DELETE SET NULL,   -- set for "me"
    created_at  TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS group_members (
    group_id   INTEGER NOT NULL REFERENCES expense_groups(id) ON DELETE CASCADE,
    member_id  INTEGER NOT NULL REFERENCES members(id) ON DELETE RESTRICT,
    joined_at  TEXT    NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (group_id, member_id)
);

CREATE TABLE IF NOT EXISTS shared_expenses (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id      INTEGER NOT NULL REFERENCES expense_groups(id) ON DELETE CASCADE,
    description   TEXT    NOT NULL CHECK (length(trim(description)) > 0),
    amount_cents  INTEGER NOT NULL CHECK (amount_cents > 0),
    date          TEXT    NOT NULL CHECK (date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    paid_by       INTEGER NOT NULL REFERENCES members(id) ON DELETE RESTRICT,
    category_id   INTEGER NOT NULL REFERENCES categories(id) ON DELETE RESTRICT,
    split_method  TEXT    NOT NULL CHECK (split_method IN ('equal', 'custom', 'percentage')),
    notes         TEXT    NOT NULL DEFAULT '',
    created_at    TEXT    NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_shared_group ON shared_expenses(group_id);

CREATE TABLE IF NOT EXISTS expense_participants (
    expense_id   INTEGER NOT NULL REFERENCES shared_expenses(id) ON DELETE CASCADE,
    member_id    INTEGER NOT NULL REFERENCES members(id) ON DELETE RESTRICT,
    share_cents  INTEGER NOT NULL CHECK (share_cents >= 0),
    percentage   TEXT,                       -- stored as exact decimal text for % splits
    PRIMARY KEY (expense_id, member_id)
);

-- A settlement is a completed payment between two members of a group.
CREATE TABLE IF NOT EXISTS settlements (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id      INTEGER NOT NULL REFERENCES expense_groups(id) ON DELETE CASCADE,
    from_member   INTEGER NOT NULL REFERENCES members(id) ON DELETE RESTRICT,
    to_member     INTEGER NOT NULL REFERENCES members(id) ON DELETE RESTRICT,
    amount_cents  INTEGER NOT NULL CHECK (amount_cents > 0),
    date          TEXT    NOT NULL CHECK (date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    notes         TEXT    NOT NULL DEFAULT '',
    created_at    TEXT    NOT NULL DEFAULT (datetime('now')),
    CHECK (from_member <> to_member)
);
CREATE INDEX IF NOT EXISTS idx_settlements_group ON settlements(group_id);
"""

REQUIRED_TABLES = (
    "users", "categories", "transactions", "budgets", "expense_groups",
    "members", "group_members", "shared_expenses", "expense_participants", "settlements",
)

# (name, kind, color, icon glyph from Segoe Fluent Icons)
# Colors follow a validated colorblind-safe categorical order; the last two
# expense categories fold to neutral greys because 8 hues is the safe maximum.
DEFAULT_CATEGORIES = [
    ("Food & Drinks", "expense", "#3987E5", "\uEC32"),
    ("Transportation", "expense", "#D95926", "\uE804"),
    ("Shopping", "expense", "#199E70", "\uE7BF"),
    ("Entertainment", "expense", "#C98500", "\uE7FC"),
    ("Education", "expense", "#D55181", "\uE7BE"),
    ("Healthcare", "expense", "#0CA30C", "\uE95E"),
    ("Bills", "expense", "#9085E9", "\uE8A5"),
    ("Travel", "expense", "#E66767", "\uE709"),
    ("Personal", "expense", "#8A97B0", "\uE77B"),
    ("Other", "expense", "#5B6680", "\uE712"),
    ("Salary", "income", "#3987E5", "\uE825"),
    ("Freelance", "income", "#199E70", "\uE7F4"),
    ("Investments", "income", "#9085E9", "\uE9D2"),
    ("Gifts", "income", "#D55181", "\uE719"),
    ("Other Income", "income", "#8A97B0", "\uE712"),
]
