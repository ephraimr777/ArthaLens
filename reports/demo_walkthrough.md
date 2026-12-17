# ARTHALENS — Demo Walkthrough

**Version:** v1.1.1 — Final Verified Release
**Date:** December 2026  
**Platform:** macOS / Windows 10 / Windows 11  
**Python:** 3.9+ (tested on 3.9.6 and 3.13)

---

## Overview

This walkthrough explains how to install, launch, and demonstrate all seven pages of the ARTHALENS dashboard. It is intended for academic demonstrations, project reviewers, and handover recipients.

**ARTHALENS** is a Multi-User Financial Transaction Intelligence & Spending Analytics Platform. It automatically ingests, categorizes, and analyses Indian bank/UPI transaction data, then presents insights through a polished 7-page Streamlit dashboard.

---

## Step 1 — Prerequisites

Before starting, verify the following are installed:

| Requirement | Minimum Version | Check Command |
|-------------|-----------------|---------------|
| Python | 3.9 | `python --version` (Windows) or `python3 --version` (macOS/Linux) |
| pip | bundled with Python | `python -m pip --version` (Windows) or `python3 -m pip --version` (macOS/Linux) |

No external database server or cloud service is required. SQLite is part of the Python standard library.

---

## Step 2 — Install Dependencies

Navigate to the `ARTHALENS/` project folder, then install all dependencies:

```bash
# Run from the project root in Windows PowerShell:
python -m pip install -r requirements.txt

# macOS / Linux:
python3 -m pip install -r requirements.txt
```

The `requirements.txt` includes:

```
pandas>=2.0
numpy>=1.24
openpyxl>=3.1
streamlit>=1.40
plotly>=5.20
scipy>=1.11
pytest>=8.0
```

> **Note:** `scipy` is required for the Z-score anomaly detection algorithm. If you see an import error for `scipy.stats`, install it separately: `pip install scipy`.

---

## Step 3 — Verify the Database

The production database is located at:

```
ARTHALENS/database/arthalens.db
```

It is pre-populated with 3,335 synthetic transactions across three demo users. No initialization is needed.

To verify before launching:

```powershell
python -c "import sqlite3; conn=sqlite3.connect('database/arthalens.db'); n=conn.execute('SELECT COUNT(*) FROM transactions').fetchone()[0]; print('{} transactions in database'.format(n)); conn.close()"
```

Expected output: `3335 transactions in database`

---

## Step 4 — Start the Application

From inside the `ARTHALENS/` directory:

```bash
# From the project root in Windows PowerShell:
python -m streamlit run app.py
```

For a live demo that should not write to the project database, use the disposable-database setup in [college_demo_execution_report.md](../docs/college_demo_execution_report.md) before launching Streamlit.

The application opens automatically in your default browser at:

```
http://localhost:8501
```

If the browser does not open automatically, copy the URL from the terminal output and paste it into your browser manually.

---

## Step 5 — Select a Demo User

The sidebar displays an **Active Profile** selector. Three demo users are available:

| User ID | Dataset | Transactions | Period |
|---------|---------|-------------|--------|
| **user_003** | synthetic_12_month_statement.csv | 2,393 | Oct 2025 – Sep 2026 (12 months) |
| **user_001** | bank_a_user_001.csv | 471 | Oct 2025 – Sep 2026 (12 months) |
| **user_002** | bank_b_user_001.csv | 471 | Oct 2025 – Sep 2026 (12 months) |

**For the richest demo experience, select `user_003` first** — it has 12 months of data and 205 anomalies detected.

> All data is **synthetic/pseudonymous**. No real personal financial data is included.

---

## Step 6 — Page 1: Executive Overview

Navigate to **📊 Executive Overview** in the sidebar.

**What to demonstrate:**

1. **KPI cards at the top:** Total Income, Total Expenses, Net Savings, Savings Rate — all in INR
2. **Monthly Trends chart:** Income vs. Expenses bar chart across all 12 months
3. **Category Breakdown:** Donut chart of spending by category
4. **Top Merchants table:** Top 10 merchants by total spend
5. **Anomaly Alerts section:** Count of flagged transactions with severity indicators
6. **Recurring Payments summary:** Active recurring groups detected

**Talking points:**
- Income and expenses are computed live from the SQLite database — no hardcoded values
- Transfers (UPI person-to-person payments) are **excluded** from expense totals to avoid inflation
- The savings rate for `user_003` is approximately 18% over 12 months

---

## Step 7 — Page 2: Personal Analytics

Navigate to **👤 Personal Analytics**.

**What to demonstrate:**

1. **Monthly Income & Expenses chart:** Stacked area or line chart
2. **Spending by Category:** Horizontal bar chart sorted by spend
3. **Spending by Merchant:** Top merchants by frequency and amount
4. **Payment Methods:** Pie chart of UPI vs. NEFT vs. IMPS vs. Card
5. **Month-over-Month comparison:** % change in expenses

**Switch users** to see different spending profiles:
- `user_001` / `user_002`: Shorter 3-month windows, smaller totals
- `user_003`: Full 12-month view with seasonal variation

---

## Step 8 — Page 3: Transaction Explorer

Navigate to **🔍 Transaction Explorer**.

**What to demonstrate:**

1. **Search box:** Type `"Swiggy"` to filter to food delivery transactions
2. **Date filter:** Select a specific month range
3. **Category filter:** Select `Transportation` to see all Uber/Ola/auto payments
4. **Payment method filter:** Filter by UPI only
5. **Sorting:** Click column headers to sort by amount or date
6. **Manual category correction:** Enter a Transaction ID, choose a new category, and click **Apply Correction**
   - The correction is persisted to `category_corrections` table in SQLite
   - The transaction's `is_manual_override` flag is set to `1`
7. **CSV Export:** Click the **⬇️ Download filtered transactions as CSV** button to export filtered transactions

---

## Step 9 — Page 4: Recurring Payments

Navigate to **🔁 Recurring Payments**.

**What to demonstrate:**

1. **Recurring groups detected:** Each row shows a merchant with payment pattern
2. **Columns to highlight:**
   - **Merchant Name** — normalized (e.g., `Hotstar`, `Netflix`, `Housing Rent`)
   - **Frequency** — Monthly / Weekly
   - **Average Amount** — INR, with range if variable
   - **Last Payment** — most recent transaction date
   - **Est. Next Payment** — clearly labelled as an *estimate*, not a confirmed date
   - **Confidence** — percentage indicating detection reliability
3. **User isolation:** Switch to `user_001` to verify different recurring groups

**Key point:** "Estimated next payment" is derived from median payment interval — it is not a bank-confirmed future transaction.

---

## Step 10 — Page 5: Anomaly Insights

Navigate to **⚠️ Anomaly Insights**.

**What to demonstrate:**

1. **Anomaly summary:** Total flagged, % of transactions, by severity (High/Medium/Low)
2. **Detection methods displayed:** IQR (interquartile range) or Z-score
3. **Individual anomaly cards:** Each shows:
   - Merchant, category, amount
   - Detection note (e.g., "Amount ₹8,500 is 3.2σ above category mean")
   - Historical context (category average for comparison)
   - Review priority badge
4. **Acknowledge button:** Click to mark a transaction as reviewed
   - Sets `is_anomaly=0` on the transaction
   - Removes the acknowledged row from `anomaly_results` and refreshes the list immediately

**Key point:** High anomaly rate (~8.8% for `user_003`) is intentional — it reflects real seasonal variation in bills and dining spend. The UI labels them "transactions requiring review", not fraud.

---

## Step 11 — Page 6: Multi-User Insights

Navigate to **👥 Multi-User Insights**.

**What to demonstrate:**

1. **Three user profiles shown side by side**
2. **Financial summaries per user:** Income, Expenses, Savings, Savings Rate
3. **Spending by category comparison:** Grouped bar chart across all three users
4. **Recurring payments and anomaly count per user**
5. **User isolation verification:** Click on a user card — only their transactions appear

**Key point:** No transaction data "leaks" between users. All queries are parameterized with `user_id`.

---

## Step 12 — Page 7: Data Management

Navigate to **📁 Data Management**.

**What to demonstrate:**

1. **File Upload section:**
   - Drag-and-drop a CSV or XLSX file
   - Supported bank formats: Bank A (Debit/Credit columns), Bank B (single Amount + Dr/Cr flag), Bank C (complex multi-row headers)
   - File size limit enforced; invalid types rejected
2. **Bank format detection:** System automatically detects format after upload
3. **Column mapping preview:** Shows how source columns map to ARTHALENS fields
4. **Validation summary:** Displays valid/invalid row counts before import
5. **Duplicate detection:** SHA-256 fingerprint prevents re-importing the same file
6. **Import History table:** Lists all previous uploads with timestamps, row counts, and success/failure status
7. **Sample Dataset Load button:** Load pre-packaged synthetic data without uploading a file
8. **Export button:** Download all transactions for a user as CSV
9. **Safe Deletion:** Delete user transactions with a two-step confirmation dialog — prevents accidental deletion

---

## Step 13 — Running Tests

To verify the codebase is intact:

```bash
cd ARTHALENS
python -m pytest tests/ -v
```

Expected output:

```
test_phase1.py::           88 passed
test_phase2.py::           88 passed
test_phase3.py::           84 passed
test_stage1_bugfixes.py::  24 passed
test_stabilization.py::    49 passed
=========================== 333 passed in X.XXs ===========================
```

---

## Troubleshooting

| Problem | Likely Cause | Fix |
|---------|-------------|-----|
| `ModuleNotFoundError: streamlit` | Dependencies not installed | Run `pip install -r requirements.txt` |
| `sqlite3.OperationalError: attempt to write a readonly database` | Database folder is read-only | `chmod 755 database/` on macOS/Linux |
| App shows "0 transactions" | Running from wrong directory | Ensure you `cd ARTHALENS` before running |
| `ImportError: scipy` | scipy not installed | `pip install scipy` |
| Browser does not open | Streamlit configured for headless mode | Manually open `http://localhost:8501` |

---

## Application Architecture Summary

```
ARTHALENS/
├── app.py                      ← Streamlit entry point (run this)
├── pages/                      ← 7 dashboard pages
│   ├── 1_Executive_Overview.py
│   ├── 2_Personal_Analytics.py
│   ├── 3_Transaction_Explorer.py
│   ├── 4_Recurring_Payments.py
│   ├── 5_Anomaly_Insights.py
│   ├── 6_MultiUser_Insights.py
│   └── 7_Data_Management.py
├── src/                        ← All business logic (no Streamlit here)
│   ├── utils/database.py       ← SQLite CRUD
│   ├── ingestion/              ← CSV/XLSX loading + validation
│   ├── cleaning/               ← Merchant normalization + dedup
│   ├── categorization/         ← 18-category rule engine
│   ├── analytics/              ← Financial calculations
│   └── detection/              ← Recurring + anomaly detection
├── database/arthalens.db        ← Production SQLite database
├── data/sample/                ← Synthetic demo CSV files
├── tests/                      ← 333 pytest tests
└── docs/                       ← Project documentation
```

---

## Important Limitations

1. **No authentication** — all users are demo profiles. Do not use with real financial data until proper authentication is implemented.
2. **INR only** — no multi-currency support.
3. **SQLite** — not suitable for concurrent production use. Migrate to PostgreSQL for multi-user production.
4. **No PDF parsing** — only CSV and XLSX formats supported.
5. **Estimated next payment** — these are predictions from median intervals, not bank-confirmed dates.

---

## Contact and Repository

This is an academic project deliverable. Source code is maintained in the `ARTHALENS/` subfolder of the project workspace.

For questions about the codebase, see `docs/handover.md` and `docs/decisions.md`.
