# ARTHALENS v1.1.1 — Complete Project Understanding & Run Guide

**Purpose:** One simple, complete document explaining how to run **ARTHALENS** in IBM Bob without errors, how the whole system works under the hood, and how to explain every feature clearly to college judges.

---

## 1. What ARTHALENS Is (30-Second Summary)

When people download bank or UPI statements as CSV or Excel files, the transaction descriptions look messy and confusing—for example:
- `PHONEPE*SWIGGY`
- `UPI/621427/MCDONALDS/oksbi`
- `IMPS/P2A/971434/Vikas Jain`
- `NEFT-HDFC0001234-SALARY-SEP`

Without automation, someone has to manually read hundreds of rows every month just to know where their money went.

**ARTHALENS** solves this locally (no cloud, no API keys, no external servers) using **Python, Streamlit, SQLite, Pandas, and Plotly**. You feed in a CSV or Excel statement, and ARTHALENS automatically:
1. Detects the bank format and validates rows
2. Cleans descriptions and extracts real merchant names
3. Prevents duplicate imports using SHA-256 fingerprints
4. Categorizes every transaction into **18 categories**
5. Separates real expenses from person-to-person transfers
6. Detects **recurring payments** (subscriptions, rent, SIPs) and **anomalies** (unusually large expenses)
7. Presents everything in a **7-page responsive ArthaLens dashboard**

---

## 2. How to Run ARTHALENS in IBM Bob (Without Any Error)

Always run commands inside **`ARTHALENS/`** (not the parent `ibmbob/` directory, so Streamlit loads `.streamlit/config.toml`, `app.py`, `pages/`, and `assets/style.css`).

### Option A — Standard Run (Uses `database/arthalens.db`)

From PowerShell, with the current directory set to the project root:

```powershell
python -m streamlit run app.py
```

Open **http://localhost:8501** in your browser. Press `Ctrl+C` in the terminal to stop.

### Option B — Safe Demo Run (Uses a Disposable Database)

Recommended for live demonstrations where you plan to upload files, edit categories, acknowledge anomalies, or test deletion without changing `database/arthalens.db`:

For a demo that should not write to the project database, follow the Windows PowerShell setup in [college_demo_execution_report.md](./college_demo_execution_report.md). It creates a unique disposable database under `%TEMP%`; run its preparation and startup commands in the same PowerShell session.

### Option C — Run the Automated Test Suite

```bash
python -m pytest tests/ -q
```
Expected result: **`333 passed`** (0 failures, 0 skipped, 0 warnings).

### Troubleshooting Quick Fixes

| Issue | Fix |
|---|---|
| `python` or `streamlit` command not found | Run `python -m streamlit run app.py` and `python -m pytest tests/ -q` from the project root |
| App shows wrong files or missing pages | Confirm the current directory is the `ARTHALENS/` project root (for example, run `Get-Location` and check for `app.py`) |
| Port `8501` already in use | Add `--server.port 8506` and open `http://localhost:8506` |
| Streamlit cannot access its configuration or the project files | Check that your Windows account has read/write access to the project and its user configuration directory |

---

## 3. How ARTHALENS Works Behind the Scenes (6-Step Pipeline)

Every file imported into ARTHALENS goes through six clear stages:

1. **Format Detection & Column Mapping** (`src/ingestion/loader.py`, `column_mapper.py`)
   - Supports **Bank A** (`Debit`/`Credit`), **Bank B** (`Withdrawal Amt`/`Deposit Amt`), **Bank C** (multi-row account metadata header + single `Amount` + `Dr/Cr` flag), and **generic CSV/XLSX**.
   - Automatically skips Bank C's top header rows and maps native column names to ARTHALENS's standard internal fields.

2. **Row Validation** (`src/ingestion/validator.py`)
   - Checks every row for a valid date (multiple Indian/ISO formats), non-empty description, and positive numeric amount.
   - Summary/footer rows (like `"Closing Balance"`) or bad rows are rejected with clear line-by-line reasons instead of crashing.

3. **Cleaning & Merchant Normalization** (`src/cleaning/cleaner.py`, `merchant_normalizer.py`)
   - Identifies the payment channel (`UPI`, `NEFT`, `IMPS`, `POS`, `BBPS`, `ATM`, `CHEQUE`, etc.).
   - Strips payment-gateway prefixes and bank suffixes using 90+ regex patterns—so `PHONEPE*SWIGGY`, `BHIM*SWIGGYBLR`, and `UPI/522540/SWIGGY/oksbi` all unify to **`Swiggy`**.

4. **SHA-256 Deduplication** (`src/cleaning/deduplicator.py`)
   - Generates a unique SHA-256 fingerprint per row (`user_id + file_name + date + raw_description + amount`) backed by a `UNIQUE` database constraint.
   - Re-uploading the same statement inserts **0 duplicates** and reports how many duplicates were skipped.

5. **Rule-Based 18-Category Classification** (`src/categorization/categorizer.py`)
   - Classifies every transaction into one of **18 categories**:
     - **15 Expense categories:** Food & Dining, Groceries, Transportation, Shopping, Housing & Rent, Utilities, Healthcare, Education, Entertainment, Travel, Subscriptions, Personal Care, Investments, Cash Withdrawals, Other
     - **2 Income categories:** Salary & Income, Refunds
     - **1 Transfer category:** Transfers (person-to-person UPI/IMPS transfers)
   - **Key design rule:** Transfers are **excluded** from both Income and Expenses so sending money to a friend never inflates spending.

6. **SQLite Storage** (`src/utils/database.py`)
   - Uses **9 relational tables**: `users`, `categories`, `data_sources`, `upload_batches`, `transactions`, `merchant_rules`, `recurring_payments`, `anomaly_results`, `category_corrections`.
   - Enforces `PRAGMA foreign_keys = ON`, `PRAGMA journal_mode = WAL`, and `PRAGMA busy_timeout = 5000`.

---

## 4. All Features & 7 Pages Explained Simply

### Sidebar (Global Controls)
- **7-page navigation** (and collapsible via the top chevron button).
- **Active Profile switcher** (`user_001`, `user_002`, `user_003` — plus any newly uploaded user profiles). Switching users updates personal pages immediately while keeping every query isolated with `WHERE user_id = ?`.
- **Live transaction counter** and synthetic-data notice.

### Page 1: 📊 Executive Overview (`pages/1_Executive_Overview.py`)
- **What it shows:** The big-picture summary for the selected user:
  - **5 KPI cards:** Total Income, Total Expenses, Net Savings, Savings Rate %, Transactions
  - **4 Plotly charts:** Monthly Income vs Expenses bar chart, Spending by Category donut chart, Top 10 Merchants horizontal bar chart, Payment Method Distribution donut
  - **Bottom summary sections:** 10 Recent Transactions, High-Priority Anomaly Alerts, and Top Recurring Payments cards
- **Demo figures (`user_003`, 12 months):** Income `₹35.64L`, Expenses `₹29.19L`, Net Savings `₹6.45L`, Savings Rate `18.1%`, `2,393` transactions.

### Page 2: 👤 Personal Analytics (`pages/2_Personal_Analytics.py`)
- **What it shows:** Deeper spending trends over time for the selected user:
  - Income, Expenses, Net Savings, Savings Rate, date range, and **total Transfers excluded**
  - **Monthly Income vs Expenses** + **Monthly Net Savings** (green positive vs red negative months)
  - **Category Spending** donut + detailed table (% share and transaction count)
  - **Top 12 Merchants**, **Payment Method Distribution**, **Month-over-Month (MoM) Expense Change %** line chart, and **Income Breakdown**

### Page 3: 🔍 Transaction Explorer (`pages/3_Transaction_Explorer.py`)
- **What it does:** Search, filter, inspect, customize, export, and correct individual transactions:
  - **6 Filters:** Description search, From date, To date, Category, Merchant, Type (`debit`/`credit`), Payment Method
  - **Live Filtered KPIs:** Results count, Total Debits, Total Credits, Net
  - **Interactive Table:** Includes **Show/hide columns** menu, table search, fullscreen, and status flags (`🔁` recurring, `⚠️` anomaly, `✏️` manual override)
  - **CSV Browser Download:** Click **⬇️ Download filtered transactions as CSV** to download only the active filtered rows as a clean UTF-8 CSV
  - **Manual Category Correction:** Enter a Transaction ID, pick a new category, optionally add a note, and click **Apply Correction**. Sets `is_manual_override = 1` and logs the change in `category_corrections` so future auto-categorization never overwrites your manual choice.

### Page 4: 🔁 Recurring Payments (`pages/4_Recurring_Payments.py`)
- **What it does:** Automatically identifies subscriptions, rent, bills, and regular habits:
  - **Two-tier detection (`src/detection/recurring.py`):**
    1. **Monthly-bucket (Tier 1):** Merchant appears in **≥ 3 distinct months** with consistent minimum monthly amounts (Coefficient of Variation `CV ≤ 0.3`).
    2. **Weekly-interval (Tier 2):** Median interval **7–10 days** across ≥ 3 weeks (`CV ≤ 0.5`).
  - **Smart subscription proxy:** Only the lowest-amount transaction per month for a recurring merchant gets `is_recurring = 1`, so an unusually expensive food order from Domino's or Zomato can still be caught as an anomaly.
  - **Next Expected (est.):** Advances `last_date` by 30 days (monthly) or 7 days (weekly) until today/future, always clearly labelled **`(est.)`** because it is a prediction, not a bank confirmation.
  - Includes **Re-detect Recurring** button, amount bar chart, and **Detection Details** notes.

### Page 5: ⚠️ Anomaly Insights (`pages/5_Anomaly_Insights.py`)
- **What it does:** Flags statistically unusual expenses requiring user review (clearly framed as *unusual spending to check*, not proof of fraud):
  - **Two detection methods (`src/detection/anomaly.py`):**
    1. **IQR (Interquartile Range):** Flags expenses above `Q3 + 1.5 × IQR` (run per-category and globally; recurring transactions `is_recurring = 1` are excluded from the global pool so expected rent/SIPs don't trigger false alarms).
    2. **Per-Category Z-score:** For categories with `≥ 3` transactions, flags positive outliers with `Z ≥ 3.0`.
  - **UI features:** High/Medium/Low priority KPIs, Priority/Method/Category filters, **Transaction Detail** view with exact statistical evidence, **Acknowledge — Mark as Reviewed** button (clears `is_anomaly = 0` and deletes from `anomaly_results`), Histogram, Category breakdown chart, and **Re-detect Anomalies** button.

### Page 6: 👥 Multi-User Insights (`pages/6_MultiUser_Insights.py`)
- **What it does:** Compares financial behavior across all profiles in the database without leaking personal descriptions:
  - Uses pseudonymous labels (**User A**, **User B**, **User C**)
  - Displays **User Financial Summaries**, **Income vs Expenses Comparison**, **Aggregate Monthly Spending**, **Category Spending Comparison by User**, **Aggregate Category Totals**, and **Recurring & Anomaly Summary per User**

### Page 7: 📁 Data Management (`pages/7_Data_Management.py`)
- **What it does (4 Tabs):**
  1. **⬆️ Upload File:** Drag-and-drop CSV/XLSX (50 MB limit + extension check), auto-detects format, previews Column Mapping + first 10 rows + Valid/Invalid row counts, and **one-click `✅ Import Transactions`** runs ingestion + auto-categorization + recurring detection + anomaly detection together.
  2. **📦 Load Sample Data:** Loads `user_001`, `user_002`, or `user_003` individually or all 3 at once (with the same automatic categorization and detection).
  3. **📋 Import History:** Displays the `upload_batches` audit table (file name, format, total/valid/duplicate/invalid rows, timestamp) and Database Information summary.
  4. **🗑️ Delete Upload Data:** Requires typing `DELETE <user_id>` to confirm, then atomically deletes `anomaly_results`, `recurring_payments`, `category_corrections`, and `transactions` in safe foreign-key order without affecting other users.

---

## 5. Folder Structure Overview

```
ARTHALENS/
├── app.py                     # Main Streamlit entry point & sidebar
├── requirements.txt           # Project dependencies
├── .streamlit/config.toml     # 50 MB upload limit + dark theme config
├── assets/style.css           # ArthaLens responsive light styling
├── pages/                     # 7 interactive Streamlit pages
├── src/
│   ├── analytics/             # financial.py, multiuser.py
│   ├── categorization/        # categorizer.py, manual_correction.py
│   ├── cleaning/              # cleaner.py, merchant_normalizer.py, deduplicator.py
│   ├── detection/             # recurring.py, anomaly.py
│   ├── ingestion/             # loader.py, column_mapper.py, validator.py, pipeline.py
│   └── utils/                 # database.py, ui_helpers.py
├── data/sample/               # Synthetic Bank A, Bank B, Bank C, and 12-month CSVs
├── database/arthalens.db       # Pre-populated SQLite database (3,335 synthetic rows)
├── tests/                     # 333 automated pytest tests (all passing)
└── docs/ & reports/           # Verification, demo, and presentation guides
```

---

## 6. Key Things Verified & Limitations to Be Honest About

### Verified Quality
- **333 / 333** automated tests passing (`test_phase1.py`, `test_phase2.py`, `test_phase3.py`, `test_stage1_bugfixes.py`, `test_stabilization.py`).
- Live headless Chromium verification completed for **all 7 pages**, **Show/hide columns**, **Sidebar collapse/expand**, and **actual CSV browser downloads** with **0 console or page errors**.
- Independent SQL verification confirmed income, expense, net savings, transfer exclusion, and category percentages match raw database totals.

### Honest Limitations (Good to State Openly to Judges)
1. **Simulated profile switcher, not real authentication:** There is no login/password or HTTP session security; it is scoped for local/college demonstration.
2. **INR & CSV/XLSX only:** Multi-currency conversion, PDF bank statements, and live bank APIs are not implemented.
3. **Synthetic demo data:** All 3,335 pre-loaded records are synthetic/pseudonymous (11 of 18 categories populated by demo data; all 18 covered by unit tests).
4. **Local SQLite scope:** Designed for single-node local use (`WAL` + `busy_timeout=5000`), not high-concurrency cloud production.
5. **Predictions are estimates:** Recurring "Next Expected" dates are median-interval projections, and anomaly detection requires `≥ 3` transactions per category for statistical validity.
