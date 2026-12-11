# Personal Finance & Expense Manager (FinanceFlow)

A desktop app for tracking personal income, expenses, monthly budgets and shared group expenses, written in Python. Its main feature is the **Smart Group Expense Splitter**. It splits a shared bill equally, by custom amounts or by percentage. It then works out each friend's balance and the **smallest possible number of transfers** that settles the whole group.

Built with **CustomTkinter** · **SQLite** · **Matplotlib** · **pandas** · **ReportLab** · **OpenPyXL**.
It runs completely offline on Windows.

---

## 1. Features

| Area | What you can do |
|---|---|
| **Dashboard** | Gradient *Total Balance* card plus KPI cards (income, expenses, remaining budget, transaction count, group balance). Budget alerts, an income-vs-expenses chart, an expense-distribution donut, a 12-month spending trend, budget progress bars and recent transactions. Everything refreshes automatically after any change. |
| **Transactions / Income / Expenses** | Add, edit, duplicate and delete transactions. Live search, filters (type, category, period or custom date range, payment method), sorting by column heading, summary chips and a per-category breakdown panel. You can also import transactions from CSV. |
| **Categories** | 15 default categories (10 expense, 5 income), each with a color and icon. You can add, rename, recolor or re-icon categories; a category can only be deleted when nothing uses it. Shows totals per category, the most expensive category and a statistics chart. |
| **Monthly Budgets** | An overall monthly limit plus per-category limits. Shows remaining amount, utilization %, safe daily spend, month-end projection and a planned-vs-actual chart. Budgets can be copied from the previous month. **Alert levels:** Normal below 75%, Warning at 75% or more, Critical at 90% or more, Exceeded above 100%. |
| **Group Expenses** *(main feature)* | Groups each keep their own history. Shared expenses can be split **Equal / Custom / Percentage**, with a live preview that checks the split while you type. Shows each member's balance (paid, fair share, settled, net). The **minimum-transfer settlement plan** has *Mark paid*, partial *Record payment* and *Undo*. Each group has its own dashboard: KPIs, a contribution chart and a category donut. |
| **Friends & Members** | A global friends list, with each friend's balance in every group and across all groups. |
| **Financial Analytics** | Highest and lowest spending month, most expensive category, average daily and monthly spending, savings rate, monthly savings, this-month-vs-last-month comparison, category trends and spending by weekday. **Smart Insights** are calculated from the stored records. |
| **Reports & Export** | PDF reports: monthly, annual, by category, by group, and a settlement statement for one member. Each includes charts and tables. Data exports to CSV and multi-sheet Excel, and transactions can be imported from CSV. |
| **Settings** | Dark/light theme, currency (default EGP), date format, profile name, database backup and validated restore, demo data, reset, and an *About* panel. |

Keyboard shortcuts: `Ctrl+N` new expense · `Ctrl+I` new income · `Ctrl+G` group expense · `Ctrl+1…9` switch pages · `Ctrl+Enter` saves a dialog.

---

## 2. Installation (Windows)

You need **Python 3.11 or newer** (it was developed and tested with Python 3.14.4).

```powershell
cd PersonalFinanceManager
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

You can also double-click **`run.bat`**. On the first run it creates the virtual environment and installs the dependencies, then it starts the app.

## 3. Running the application

```powershell
python main.py                                # your own database (data/finance.db is created on first launch)
python main.py --db data/sample_finance.db    # open the bundled demo database
python main.py --demo                         # reset data/finance.db and fill it with fresh demo data
```

On first launch the database and all its tables are created automatically, and the app offers to load demo data.

### Sample database

`data/sample_finance.db` contains realistic demo data:

- 12 months of transactions (365 records): salary, freelance income, groceries, bills, transport and so on, with seasonal variation
- 14 budgets: the current and previous month, including Warning and Critical examples
- 9 members and 3 groups:
  - **Karting Day**: the example from the project specification (Ahmed 600, Mohamed 400, Ali 200, Omar 0)
  - **Dahab Trip**: uses all three split methods and has one completed settlement
  - **Apartment Flatmates**: shared bills split by percentage

The demo data is generated relative to today's date, so `--demo` always gives you a populated current month.

## 4. Running the tests

```powershell
python -m pytest -v
```

There are 108 tests, covering:

- income and expense CRUD and validation
- exact Decimal totals
- budget levels and calculations
- equal, custom and percentage splitting
- member balances
- the settlement optimizer (checked against a brute-force solver)
- settlement validation
- group rules
- persistence across restarts
- backup and restore
- every PDF, CSV and Excel export
- CSV import
- analytics and insights
- a GUI smoke test that drives every page in both themes, and the dialogs, in a hidden window

The latest results are in [`TEST_RESULTS.md`](TEST_RESULTS.md).

---

## 5. Architecture

```
PersonalFinanceManager/
├── main.py                    # entry point (CLI flags, DPI awareness, first-launch demo offer)
├── config.py                  # paths, constants, persisted AppSettings (JSON)
├── run.bat                    # one-click Windows launcher
├── database/
│   ├── schema.py              # DDL with CHECK constraints & foreign keys, default categories
│   └── db_manager.py          # safe sqlite3 wrapper: parameterized queries, transactions, backup/restore
├── models/                    # dataclasses: Transaction, Category, Budget(+Status), Group, SharedExpense, Member(+Balance) …
├── services/                  # all business logic - no UI code
│   ├── money.py               # Decimal parsing/formatting, integer-cents conversion
│   ├── validators.py          # reusable input validation
│   ├── finance_service.py     # categories + transactions, filters, totals
│   ├── budget_service.py      # budgets, utilisation, alerts
│   ├── expense_splitter.py    # pure split algorithms (equal / custom / percentage)
│   ├── group_service.py       # groups, members, shared expenses
│   ├── settlement_service.py  # balances + minimum-transfer optimiser + settlements
│   ├── analytics_service.py   # pandas metrics + smart insights
│   ├── report_service.py      # PDF (ReportLab + Matplotlib), CSV, Excel
│   └── sample_data.py         # deterministic demo data
├── ui/                        # CustomTkinter presentation layer
│   ├── app.py                 # main window, sidebar, page routing, change propagation
│   ├── theme.py · widgets.py  # design tokens + reusable components (cards, tables, charts, dialogs, date picker)
│   └── dashboard.py · transactions.py · categories.py · budgets.py · groups.py ·
│       members.py · analytics.py · reports.py · settings.py
├── assets/icons/              # application icon (UI icons use the Windows Segoe Fluent Icons font)
├── data/                      # finance.db (your data), sample_finance.db, settings.json
├── reports/                   # default output folder for generated reports
└── tests/                     # pytest suite
```

**Layers:** UI → services → database. The UI never runs SQL, and services never import Tkinter. When a page changes data it calls `app.data_changed()`. The page on screen redraws right away, and every other page is marked stale and redraws the next time it is opened. That keeps the dashboard in sync without wasted redraws.

### Database schema (SQLite)

`users` · `categories` · `transactions` · `budgets` · `expense_groups` · `members` · `group_members` · `shared_expenses` · `expense_participants` · `settlements`

- **Money is stored as INTEGER minor units** (`amount_cents`) and handled in Python as `decimal.Decimal`. No floating-point value ever touches a balance.
- `CHECK` constraints reject non-positive amounts, malformed dates, unknown types and payment methods, and self-payments. Foreign keys are switched on for every connection.
- `ON DELETE CASCADE` removes a group's expenses, shares and settlements together with the group. `RESTRICT` protects categories and members that are still in use.
- Partial unique indexes guarantee one overall budget and one budget per category for each month.
- Multi-step writes (a shared expense plus its participants, CSV import, demo seeding) are atomic.

### Key algorithms

- **Splitting with exact cents.** An equal split hands out leftover cents in order (100 / 3 = 33.34 + 33.33 + 33.33). A percentage split uses the *largest-remainder method*, so the shares always add up to the exact total. Custom amounts must match the total exactly, and percentages must total exactly 100%.
- **Balances.** `net = paid − fair share + settlements sent − settlements received`. A positive net means the member should receive money; a negative net means they owe.
- **Minimum transfers.** A group whose n members have non-zero balances can settle in `n − k` transfers, where *k* is the largest number of separate sub-groups whose balances each add up to zero. The app finds *k* with a bitmask dynamic program, which gives a **provably minimal** plan for up to 14 members with non-zero balances (larger groups use a greedy fallback that needs at most n − 1 transfers). The tests check it against a brute-force solver.
- **Settlement safety.** A payment is refused if it is larger than what the payer owes, or larger than what the payee is owed.

---

## 6. Validation & error handling

The app checks input before saving anything:

- Negative or zero amounts, non-numbers and amounts with more than two decimals are rejected.
- Required fields cannot be empty, and dates must be real calendar dates.
- A transaction's category must match its type (income vs expense).
- Percentages must be between 0 and 100 and add up to exactly 100.
- Custom split amounts must add up to the total.
- The payer and every participant must belong to the group.
- Settlements cannot exceed the outstanding debt.
- Names cannot be duplicated, and categories or members that are still in use cannot be deleted.
- Backup files are checked before a restore.

Errors show up inside the dialog in plain language. Deleting anything asks for confirmation. Unexpected errors are caught and reported instead of crashing the app.
