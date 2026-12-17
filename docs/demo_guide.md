# ARTHALENS — Academic Demonstration Guide

**Version:** v1.1.1  
**Date:** December 2026  
**Audience:** Academic reviewers, project evaluators, technical interviewers

---

## 1. Project Introduction and Problem Statement

### The Problem

Most Indian bank and UPI transaction data arrives as downloaded CSV or Excel files. These files contain raw, unstructured descriptions such as:

```
UPI/621427/MCDONALDS/oksbi
PHONEPE*SWIGGY
IMPS/P2A/971434/Vikas Jain
NEFT SALARY CREDIT
```

Without automated processing, understanding where money goes requires manual classification of hundreds of rows every month. There is no built-in intelligence about recurring commitments, unusual spends, or month-over-month trends.

### What ARTHALENS Does

ARTHALENS is a **Multi-User Financial Transaction Intelligence and Spending Analytics Platform**. Given a bank or UPI transaction export, it automatically:

- Parses and validates the raw data
- Normalises merchant names from noisy UPI/gateway descriptions
- Classifies every transaction into one of 18 spending categories
- Detects duplicate uploads and rejects them
- Identifies recurring payments (subscriptions, rent, SIPs)
- Flags statistically unusual transactions as anomalies
- Presents a 7-page interactive dashboard

It runs entirely locally — no cloud, no API keys, no external services.

---

## 2. Technologies and Architecture

### Stack

| Component | Version | Role |
|-----------|---------|------|
| Python | 3.9+ | Core language |
| Streamlit | 1.45+ | 7-page dashboard |
| Plotly | 5.24+ | Interactive charts |
| Pandas | 2.3+ | Data manipulation |
| NumPy | 1.26+ | Numerical calculations |
| SciPy | 1.13+ | Z-score anomaly detection |
| SQLite | stdlib | Local database |
| openpyxl | 3.1+ | Excel file parsing |
| Pytest | 8+ | Automated tests |

### Architecture Pipeline

```
CSV / XLSX file
      │
      ▼
┌─────────────┐    Format detection (Bank A / B / C)
│  Ingestion  │    Column mapping
│   Layer     │    Row validation
│             │    SHA-256 deduplication
└──────┬──────┘
       │ clean, validated rows
       ▼
┌─────────────┐    Merchant normalization
│  Cleaning   │    Payment method detection
│   Layer     │    UPI/gateway prefix extraction
└──────┬──────┘
       │
       ▼
┌──────────────┐   18-category rule engine
│Categorization│   P2P transfer detection
│   Layer      │   Manual override protection
└──────┬───────┘
       │
       ▼
┌────────────────┐  Income / Expense / Savings
│  SQLite DB     │  Monthly trends
│  (arthalens.db) │  Recurring payment detection
│                │  IQR + Z-score anomaly detection
└──────┬─────────┘
       │
       ▼
┌──────────────────────────────────────────┐
│          Streamlit Dashboard             │
│  7 pages · Plotly charts · INR format   │
└──────────────────────────────────────────┘
```

### Database Schema (9 tables)

| Table | Purpose |
|-------|---------|
| `users` | Three demo profiles (user_001 / 002 / 003) |
| `categories` | 18 spending categories with type (expense / income / transfer) |
| `data_sources` | Uploaded file registry |
| `upload_batches` | Import history with row counts and status |
| `transactions` | All 3,335 transactions with category, flags, metadata |
| `merchant_rules` | Lookup table for known merchants |
| `recurring_payments` | Detected recurring groups per user |
| `anomaly_results` | Flagged transactions with detection method and evidence |
| `category_corrections` | Audit trail of manual category overrides |

---

## 3. Installation and Running ARTHALENS

### Prerequisites

- Python 3.9 or higher
- pip (bundled with Python)

### Install

```bash
cd ARTHALENS
pip install -r requirements.txt
```

### Run

```bash
# Windows PowerShell, from the project root:
python -m streamlit run app.py

# macOS / Linux, from the project root:
python3 -m streamlit run app.py
```

The application opens at **http://localhost:8501**.

> `python -m streamlit run app.py` is recommended over `streamlit run app.py` — it uses the Python interpreter from the current environment and avoids PATH issues on Windows.

### Database

The SQLite database is at `database/arthalens.db`. It is pre-populated with 3,335 synthetic transactions across three demo users. No database server or initialization step is required — SQLite is part of the Python standard library.

To inspect the database directly:

```bash
python3 -c "
import sqlite3
conn = sqlite3.connect('database/arthalens.db')
n = conn.execute('SELECT COUNT(*) FROM transactions').fetchone()[0]
print(f'{n} transactions')
conn.close()
"
```

---

## 4. How Bank / UPI Files Are Processed

### Supported Formats

| Format | Column Style | Example File |
|--------|-------------|-------------|
| Bank A | Separate Debit / Credit columns | `bank_a_user_001.csv` |
| Bank B | Single Amount + Dr/Cr flag | `bank_b_user_001.csv` |
| Bank C | Multi-row header, complex layout | `bank_c_user_001.csv` |
| Generic 12-month | Standard Date / Description / Amount | `synthetic_12_month_statement.csv` |

### Processing Steps

1. **Format detection** — columns are fingerprinted against known Bank A/B/C patterns
2. **Column mapping** — source columns are mapped to canonical fields (date, description, amount, type)
3. **Row validation** — missing dates, zero amounts, and malformed rows are rejected and reported
4. **Cleaning** — descriptions are uppercased and noise characters stripped; payment method is inferred from the description prefix (UPI, NEFT, IMPS, POS, ATM)
5. **Merchant normalization** — gateway prefixes are stripped (`PHONEPE*SWIGGY` → `Swiggy`); UPI slash formats are parsed (`UPI/621427/MCDONALDS/oksbi` → `McDonald's`); person-to-person transfers (`UPI/673365/VIKAS JAIN/paytm`) are detected as Transfers
6. **SHA-256 deduplication** — each row is fingerprinted as `SHA-256(user_id + date + description + amount)`. Duplicate uploads are detected at both batch level (same file) and row level (individual duplicate rows)

### File Size Limit

The upload interface enforces a **50 MB hard limit** and validates file extensions before reading file contents. Files larger than 50 MB or with unsupported extensions are rejected with a clear error message.

---

## 5. How Transaction Categorization Works

### 18 Categories

| Type | Categories |
|------|-----------|
| **Expense** | Food & Dining, Groceries, Transportation, Shopping, Housing & Rent, Utilities, Healthcare, Education, Entertainment, Travel, Subscriptions, Personal Care, Investments, Cash Withdrawals, Other |
| **Income** | Salary & Income, Refunds |
| **Transfer** | Transfers (excluded from all income and expense totals) |

### Rule Engine Priority

The categorizer applies rules in this order:

1. **Regex pattern matching** on the cleaned description — 90+ patterns covering merchants, UPI formats, gateway prefixes, and payment types
2. **P2P transfer heuristic** — `UPI-ref-PERSONNAME` dash format and `IMPS/P2A` patterns with no known merchant are classified as Transfers
3. **Credit with no match** → Salary & Income (conservative — an unrecognised credit is treated as income)
4. **ATM payment method** → Cash Withdrawals
5. **Fallback** → Other

### Key Design Decisions

- **Transfers are excluded** from both income and expense calculations to prevent double-counting
- **Refunds** are classified as income, reported separately from salary
- **Gateway prefixes** (`PAYTM*`, `PHONEPE*`, `GPAY*`, `BHIM*`, `BHARATPE*`) are matched with merchant-specific patterns so `GPAY*MCDONALDS` → Food & Dining
- **Manual corrections** (set via the Transaction Explorer) write `is_manual_override=1` and are **never overwritten** by the automatic rule engine

### Demo Dataset Category Distribution

| Category | Transactions |
|----------|-------------|
| Food & Dining | 779 |
| Transportation | 636 |
| Groceries | 510 |
| Transfers | 346 |
| Subscriptions | 252 |
| Utilities | 252 |
| Shopping | 224 |
| Housing & Rent | 84 |
| Investments | 84 |
| Personal Care | 84 |
| Salary & Income | 84 |

> 7 of the 18 categories (Healthcare, Education, Entertainment, Travel, Refunds, Cash Withdrawals, Other) have zero transactions in the synthetic demo dataset — not because the rules don't work, but because the synthetic data doesn't include those transaction types.

---

## 6. How Spending Analytics Are Calculated

### Financial Overview

For each user, the system computes:

```
total_income    = SUM(amount) WHERE category_type = 'income'
total_expenses  = SUM(amount) WHERE category_type = 'expense'
net_savings     = total_income − total_expenses
savings_rate    = (net_savings / total_income) × 100
```

**Transfers are always excluded** — UPI person-to-person transfers (`category_type = 'transfer'`) are not counted as either income or expense.

### Demo User Financial Figures (verified from production DB)

| User | Transactions | Income (INR) | Expenses (INR) | Net Savings | Savings Rate |
|------|-------------|-------------|----------------|-------------|-------------|
| user_001 | 471 | ₹4,20,000 | ₹3,38,125 | ₹81,875 | 19.5% |
| user_002 | 471 | ₹4,20,000 | ₹3,38,125 | ₹81,875 | 19.5% |
| user_003 | 2,393 | ₹35,64,000 | ₹29,19,356 | ₹6,44,644 | 18.1% |

### Monthly Trends

Monthly income and expense totals are computed with `strftime('%Y-%m', transaction_date)` and displayed as bar charts. user_003 covers 12 months (Oct 2025 – Sep 2026).

### Category Spending

Category totals exclude Transfers and are presented as percentage of total expenses. The top-spending categories for the demo dataset are Food & Dining, Transportation, and Groceries.

---

## 7. How Recurring Payments Are Identified

### Detection Algorithm

The recurring payment detector uses a two-tier approach:

**Tier 1 — Monthly bucket analysis:**
1. Group transactions by `merchant_name` and calendar month (`YYYY-MM`)
2. Compute the minimum transaction amount per month as the subscription-charge proxy
3. A merchant qualifies as recurring if it appears in **≥ 3 distinct months** with a coefficient of variation (CV) ≤ 0.3 on its monthly minimums

**Tier 2 — Weekly interval analysis:**
1. For merchants that don't qualify under Tier 1, compute the median interval between consecutive transactions
2. If the median interval is 7–10 days with ≥ 4 occurrences, classify as weekly recurring

### Key Design Decision

`is_recurring = 1` is set only on the **minimum-amount transaction per calendar month** for each recurring merchant — not on all transactions from that merchant. This ensures that:

- A streaming subscription (₹649/month, fixed) → all 12 transactions flagged
- A food delivery merchant (₹89–₹800/month, variable) → only the cheapest order per month is flagged; large individual orders remain detectable by anomaly detection

### Demo Recurring Groups

| User | Groups | Example Merchants |
|------|--------|------------------|
| user_001 | 13 | Netflix, Spotify, YouTube Premium, Rent, Gym, BESCOM, Domino's, Mobile Recharge |
| user_002 | 13 | Same as user_001 (same synthetic dataset) |
| user_003 | 17 | 12-month view with additional SIP, Zerodha, Groww patterns |

### Estimated Next Payment

The dashboard displays an estimated next payment date computed as:

```
next_payment = last_payment_date + median_interval_days
# If result is in the past, advance by one interval until future
```

This date is clearly labelled **"(est.)"** throughout the UI. It is a prediction based on historical patterns, not a confirmed bank transaction.

---

## 8. How Anomalies Are Detected

### Two Detection Methods

**Method 1 — Global IQR (Inter-Quartile Range):**
1. Collect all expense transactions for the user where `is_recurring = 0` (subscription-tier transactions are excluded from this pool)
2. Compute Q1, Q3, and IQR
3. Flag any transaction with `amount > Q3 + 1.5 × IQR`

**Method 2 — Per-Category Z-score:**
1. For each expense category with ≥ 3 transactions, compute the mean and standard deviation
2. Flag any transaction with `Z ≥ 3.0` (positive outliers above the category mean)

Both methods produce a `detection_note` explaining the evidence (e.g., "Amount ₹8,500 is 3.2σ above Housing & Rent mean of ₹1,200").

### Result

Each flagged transaction receives a `review_priority` label (high / medium / low) based on how far it exceeds the threshold. The `anomaly_results` table is unique on `(transaction_id, user_id)` — a transaction cannot appear twice even if both methods flag it.

### Demo Anomaly Counts

| User | Anomalies | % of Debit Txns |
|------|-----------|----------------|
| user_001 | 19 | ~4.1% |
| user_002 | 19 | ~4.1% |
| user_003 | 205 | ~8.8% |

The higher rate for user_003 reflects genuine seasonal variation in a 12-month dataset (electricity spikes, dining outliers, variable transport costs).

---

## 9. How Manual Category Corrections Work

### Flow

1. In the **Transaction Explorer** (Page 3), enter a Transaction ID in the form at the bottom
2. Choose a new category from the dropdown
3. Click **Apply Correction**

### What Happens Internally

```sql
UPDATE transactions SET category_id = <new_id>, is_manual_override = 1
WHERE transaction_id = ? AND user_id = ?

INSERT INTO category_corrections (transaction_id, user_id, old_category_id,
  new_category_id, note, corrected_at) VALUES (...)
```

- `is_manual_override = 1` permanently protects this transaction from being overwritten by the automatic categorizer
- The `category_corrections` table maintains a full audit trail with the previous category and timestamp
- If the user's data is deleted (Page 7), the category_corrections rows are deleted first (maintaining referential integrity)
- Running `apply_categories_to_db()` again will re-evaluate all transactions with `is_manual_override = 0` but will leave `is_manual_override = 1` rows untouched

---

## 10. How the SQLite Database Stores Information

### Location

```
ARTHALENS/database/arthalens.db
```

### Key Design Choices

- **WAL mode** (`PRAGMA journal_mode = WAL`) — allows concurrent reads while writing
- **Foreign key enforcement** (`PRAGMA foreign_keys = ON`) — enabled on every application connection via the centralized `get_connection()` factory
- **SHA-256 `source_fingerprint`** — UNIQUE constraint on `transactions` prevents duplicate rows
- **`is_manual_override`** — column in `transactions` table, `NOT NULL DEFAULT 0`, added to the DDL so fresh databases have it immediately
- **`UNIQUE(transaction_id, user_id)`** on `anomaly_results` — prevents duplicate anomaly records for the same transaction

### How to Browse It

Install the **SQLite Viewer** extension in VS Code, then click `arthalens.db` in the Explorer. Alternatively:

```bash
python3 -c "
import sqlite3
conn = sqlite3.connect('database/arthalens.db')
# List tables
print(conn.execute(\"SELECT name FROM sqlite_master WHERE type='table'\").fetchall())
# Count transactions per user
print(conn.execute('SELECT user_id, COUNT(*) FROM transactions GROUP BY user_id').fetchall())
conn.close()
"
```

---

## 11. Practical 5–7 Minute Demonstration Sequence

### Setup (before the demo, ~1 minute)

```bash
cd ARTHALENS
# For an isolated demo database, follow the Windows PowerShell setup in
# docs/college_demo_execution_report.md before starting the app.
python -m streamlit run app.py
```

Open **http://localhost:8501** in a browser. Select **user_003** from the sidebar — it has 12 months of data and is the richest demo profile.

---

### Minute 1 — Executive Overview (Page 1)

**Show:** The KPI cards at the top.

**Say:** "These numbers come directly from the SQLite database — there's nothing hardcoded. Income is ₹35.6 lakh, expenses ₹29.2 lakh, net savings ₹6.4 lakh at an 18.1% savings rate."

**Point to:** The monthly trends bar chart. "You can see income is flat — it's a fixed salary — while expenses vary by month due to seasonal dining and utilities."

**Point to:** The category donut chart. "Food & Dining is the largest expense category, followed by Transportation and Groceries."

---

### Minute 2 — Transaction Explorer (Page 3)

**Show:** Type "Swiggy" in the search box.

**Say:** "These are the individual Swiggy transactions. Notice the descriptions came in as raw UPI strings like `PHONEPE*SWIGGY` — the merchant normalizer extracted the merchant name."

**Show:** Select a transaction and change its category.

**Say:** "This writes `is_manual_override = 1` to the database. If I re-run the automatic categorizer, this correction will not be overwritten."

**Show:** Click "⬇️ Download filtered transactions as CSV".

**Say:** "The filtered view exports as CSV for use in Excel or other tools."

---

### Minute 3 — Recurring Payments (Page 4)

**Show:** The recurring payments table.

**Say:** "The detector uses monthly bucket analysis — it looks for merchants that appear in at least 3 distinct months with consistent amounts. Netflix is obvious: ₹649 every month. Domino's is more interesting — it appears every month but the amounts vary between ₹89 and ₹800."

**Point to:** The 'Next Expected (est.)' column.

**Say:** "These dates are predictions based on median interval, clearly labelled as estimates. They're not from the bank."

---

### Minute 4 — Anomaly Insights (Page 5)

**Show:** The anomaly summary cards.

**Say:** "205 transactions were flagged for user_003 — about 8.8% of debit transactions. Two detection methods are used: global IQR catches transactions that are outliers relative to the user's overall spend, and per-category Z-score catches transactions that are unusual within their category — like an electricity bill that's three times the typical amount."

**Point to:** A specific anomaly card.

**Say:** "Each anomaly shows the statistical evidence — for example, this transaction is 3.2 standard deviations above the Housing & Rent mean."

**Show:** Click the Acknowledge button on one anomaly.

**Say:** "Acknowledging removes it from the anomaly list and clears the flag in the database."

---

### Minute 5 — Multi-User Insights (Page 6)

**Show:** The three-user comparison section.

**Say:** "user_001 and user_002 are based on a 3-month dataset, user_003 on 12 months. All queries are parameterized with user_id — there's no cross-contamination of data between users."

**Switch users** in the sidebar to user_001.

**Say:** "The entire dashboard updates — same pages, different user's data."

---

### Minute 6 — Data Management (Page 7)

**Show:** The Upload section.

**Say:** "The application accepts CSV files in three bank formats and Excel files. Format detection is automatic. If I upload the same file twice, the SHA-256 deduplication will detect it and insert zero new rows."

**Show:** The Import History tab.

**Say:** "Every upload is logged — file name, format, rows attempted, rows inserted, and duplicates rejected."

**Show:** The Delete section (do NOT confirm deletion during demo).

**Say:** "Deletion is protected by a two-step confirmation and removes all related records — anomaly results, recurring payment groups, and manual corrections — atomically."

---

## 12. Likely Technical Questions and Accurate Answers

**Q: How does the deduplication work?**  
A: Each transaction is fingerprinted as `SHA-256(user_id + date + description_raw + amount)`. The fingerprint is stored as `source_fingerprint` with a UNIQUE constraint. If a duplicate file is uploaded, every row will fail the UNIQUE check and be counted as a duplicate — zero new rows are inserted.

**Q: How do you handle `PHONEPE*SWIGGY` and similar gateway-prefixed descriptions?**  
A: The merchant normalizer has 26 explicit gateway-prefix rules matching patterns like `(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\*SWIGGY`. After extraction, the merchant name is stored as `Swiggy`. There are also 16 UPI-slash rules for `UPI/\d+/MERCHANT/bank` format and 14 UPI-dash rules.

**Q: Why are transfers excluded from expenses?**  
A: UPI person-to-person transfers (e.g., sending ₹5,000 to a friend) are classified as `category_type = 'transfer'` and excluded from both income and expense sums. Including them would inflate expense totals and double-count money movement.

**Q: Why does Domino's appear in recurring payments even though the amounts vary?**  
A: The algorithm detects *merchant* recurrence — Domino's appears in every calendar month, so the monthly pattern is genuine. The amount variation is handled: only the minimum-amount transaction per month is flagged `is_recurring = 1`, keeping large individual orders detectable by anomaly detection.

**Q: What happens if someone uploads a 200 MB file?**  
A: The upload handler reads the file bytes, then immediately checks `len(file_bytes) > 50 * 1024 * 1024`. If exceeded, `st.error()` is called and `st.stop()` halts execution. The file content is never parsed.

**Q: Is the financial data secure?**  
A: The demo dataset is entirely synthetic — no real personal financial data is included. The application runs locally with no network calls to external services. SQL injection is prevented by parameterized queries throughout. That said, there is no authentication — this is a demo application. Production use would require an authentication layer.

**Q: Can it handle PDF bank statements?**  
A: No — only CSV and XLSX files are supported. PDF parsing was not implemented.

**Q: What database does it use?**  
A: SQLite, accessed via Python's `sqlite3` stdlib module. The database file is at `database/arthalens.db`. WAL mode and foreign key enforcement are enabled on every connection. No external database server is needed.

**Q: How many tests are there?**  
A: 333 automated tests across the project test suite, covering ingestion (Bank A/B/C), cleaning, deduplication, categorization (all 18 categories), financial calculations, recurring detection, anomaly detection, multi-user isolation, Stage 1 bug fixes, and final verification/UI fixes. All 333 pass on Python 3.9.6.

---

## 13. Known Limitations and Honest Explanations

| Limitation | Explanation |
|-----------|-------------|
| **No authentication** | All users are demo profiles. The application does not implement login, sessions, or access control. Do not use with real personal financial data until authentication is added. |
| **INR only** | No multi-currency support. All amounts are treated as Indian Rupees. |
| **SQLite single-writer** | SQLite supports concurrent readers but only one writer at a time. Normal application workflows (one user at a time) produce no lock errors. `PRAGMA busy_timeout = 5000` is set on every connection so SQLite retries for up to 5 s before raising an error. Not suitable for a high-concurrency production server. |
| **No PDF parsing** | Only CSV and XLSX formats are accepted. Bank-generated PDF statements are not supported. |
| **7 of 18 categories have no demo data** | Healthcare, Education, Entertainment, Travel, Refunds, Cash Withdrawals, and Other have categorization rules that work correctly, but the synthetic dataset does not contain those transaction types. |
| **Estimated next payment is a prediction** | The "Next Expected" date is `last_payment + median_interval`. It is not sourced from the bank and can be wrong if payment timing changes. |
| **user_001 and user_002 share the same underlying transactions** | The two 3-month demo files are the same data reformatted in Bank A and Bank B column styles, so their financial figures are identical. This is intentional for format-testing purposes. |
| **Anomaly detection needs ≥ 3–5 transactions per category** | Categories with fewer transactions skip Z-score detection. New users with few transactions will see limited anomaly results. |
| **No HTTPS or deployment configuration** | The application runs on `localhost:8501` without TLS. A reverse proxy would be required for any internet-facing deployment. |

---

*This guide reflects the actual implementation of ARTHALENS v1.1.1 as verified from the source code and production database in the final gap-closure audit (2026-12-03). All financial figures are computed from the synthetic demo dataset.*
