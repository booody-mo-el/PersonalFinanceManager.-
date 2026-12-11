# Presentation Guide (about 10 minutes)

Start the demo with **`python main.py --demo`**. It regenerates the demo data relative to today, so the current month is always populated. `data/sample_finance.db` is a ready-made copy dated November 2026. The exact percentages quoted below come from that data set and change slightly with the date.

## 1. Opening (1 min) – the problem
> "Students and young professionals lose track of where their money goes, and shared trips with friends end in awkward 'who owes whom?' conversations. FinanceFlow solves both."

## 2. Dashboard (1.5 min)
- Start with the gradient **Total Balance** card and the KPI cards. Point out the **Group Balance** card ("friends owe you…").
- **Budget notifications**: one Critical (Personal, 95%) and one Warning (Bills, 85%).
- Hover over the charts to show the interactive tooltips (Income vs Expenses, the donut, the trend line with its average).
- Press **Add Expense** (Ctrl+N), add "Lunch – 250". The cards, charts and budget bars update at once.

## 3. Transactions & Categories (1.5 min)
- Live search ("uber"), filter by period and category, then click a column heading to sort.
- Show validation: try amount `-50` or date `2026-02-30`. A clear error appears inside the dialog.
- Categories: show the colour and icon picker, the "most expensive category" card, and that deleting a category that is in use is blocked.

## 4. Budgets (1 min)
- Move through the months with ◀ ▶. Show **safe daily spend** and the **month-end projection**.
- Show the four notification levels and the planned-vs-actual chart. Point out the **Copy previous month** button.

## 5. ★ Group Expense Splitter (3 min) – the highlight
1. Open **Karting Day**, the exact example from the brief. Ahmed paid 600, Mohamed 400, Ali 200 and Omar 0, so each fair share is 300.
   - **Balances & Settle Up** shows Ahmed +300, Mohamed +100, Ali −100, Omar −300.
   - The settlement plan needs just **2 transfers**: Omar → Ahmed 300 and Ali → Mohamed 100.
2. Click **Add Shared Expense** and choose **Percentage**. Type 40 / 30 / 20 / 5. The live preview says "5% left to assign" and Save is refused. Change the last value to 10, and the preview turns green and shows each member's share.
3. Click **Mark paid** on a transfer. The balances and the plan update straight away. **Undo** restores them.
4. Click **Record payment** and try to pay more than is owed. The app refuses.
5. Open **Dahab Trip** to show the custom and percentage splits and its contribution chart.
6. Click **PDF Report** to open a professional group report.

> Talking point: *"A greedy algorithm settles a group, but not always in the fewest transfers. We model the group as a set-partition problem. A bitmask dynamic program finds the most separate zero-sum sub-groups, which gives the provably minimum number of transfers. A brute-force solver checks this in the tests."*

## 6. Analytics & Smart Insights (1 min)
- Show the KPI grid (highest and lowest month, savings rate) and switch the period.
- Read two insights aloud. Each one is computed from the database records (month-over-month change, budget usage, unusual spending spikes).

## 7. Reports, Settings & quality (1 min)
- Generate a **Monthly PDF** and an **Excel** export. Mention the CSV import.
- Settings: switch to **Light theme** live, change the currency, then **Backup** and **Restore**.
- Engineering: a layered architecture (UI → services → SQLite), Decimal money stored as integer cents, CHECK constraints and foreign keys, atomic transactions, and **108 automated tests** (`python -m pytest`).

## Likely questions
- **Why integers in the database?** Floating point can't represent 0.10 exactly. Storing minor units (cents or piasters) and using Decimal keeps every total exact.
- **What if the percentages don't divide evenly?** The largest-remainder method gives the leftover cents to the largest fractions, so the shares always add up to the total.
- **Can a member be removed from a group?** Only if they have no expenses or settlements in it. Otherwise the history and balances would no longer be correct.
- **Does it need the internet?** No. Everything is local: SQLite, local fonts and local report generation.
