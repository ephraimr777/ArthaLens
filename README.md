# ArthaLens

**Multi-User Financial Transaction Intelligence & Spending Analytics Platform**

> Automated Bank & UPI Transaction Categorization, Financial Behaviour Analysis and Anomaly Detection

---

## Project Overview

ArthaLens is a complete end-to-end financial analytics application that:
- Imports Indian bank and UPI transaction data from CSV or XLSX files
- Validates, cleans and normalizes transactions
- Automatically categorizes transactions into 18 predefined categories
- Stores records in a SQLite database with full deduplication
- Analyses spending, detects recurring payments and flags unusual transactions
- Presents insights through a polished 7-page Streamlit dashboard

---

## Features

| Feature | Status |
|---------|--------|
| CSV/XLSX ingestion (Bank A, B, C formats) | ✅ Complete |
| Flexible column mapping | ✅ Complete |
| 18-category rule-based classification | ✅ Complete |
| Manual category correction | ✅ Complete |
| SQLite database with 9 tables | ✅ Complete |
| SHA-256 source-aware deduplication | ✅ Complete |
| Financial overview (income/expenses/savings) | ✅ Complete |
| Monthly trends and MoM comparison | ✅ Complete |
| Recurring payment detection | ✅ Complete |
| Anomaly detection (IQR + Z-score) | ✅ Complete |
| Multi-user analytics | ✅ Complete |
| 7-page Streamlit dashboard | ✅ Complete |
| CSV export | ✅ Complete |

---

## Technology Stack

| Component | Version |
|-----------|---------|
| Python    | 3.9+ (tested on 3.9.6 and 3.13) |
| Streamlit | 1.45+ |
| Plotly    | 5.24+ |
| Pandas    | 2.3+ |
| NumPy     | 1.26+ |
| SciPy     | 1.13+ |
| SQLite    | stdlib |
| openpyxl  | 3.1+ |
| Pytest    | 8+ |

---

## Folder Structure

```
ARTHALENS/
├── app.py                  — Streamlit entry point
├── requirements.txt        — Pinned dependencies
├── README.md
├── .gitignore
│
├── pages/                  — Streamlit multi-page app
│   ├── 1_Executive_Overview.py
│   ├── 2_Personal_Analytics.py
│   ├── 3_Transaction_Explorer.py
│   ├── 4_Recurring_Payments.py
│   ├── 5_Anomaly_Insights.py
│   ├── 6_MultiUser_Insights.py
│   └── 7_Data_Management.py
│
├── src/
│   ├── utils/
│   │   ├── database.py         — SQLite schema & CRUD
│   │   └── ui_helpers.py       — Shared UI components & formatting
│   ├── ingestion/
│   │   ├── column_mapper.py    — Bank format detection
│   │   ├── loader.py           — CSV/XLSX loading
│   │   ├── validator.py        — Row-level validation
│   │   └── pipeline.py         — End-to-end ingestion
│   ├── cleaning/
│   │   ├── cleaner.py          — Description cleaning
│   │   ├── merchant_normalizer.py — Regex-based merchant extraction
│   │   └── deduplicator.py     — SHA-256 fingerprint dedup
│   ├── categorization/
│   │   ├── categorizer.py      — 18-category rule engine
│   │   └── manual_correction.py — User category corrections
│   ├── analytics/
│   │   ├── financial.py        — Income/expense/cashflow calculations
│   │   └── multiuser.py        — Aggregate and per-user analytics
│   └── detection/
│       ├── recurring.py        — Monthly-bucket recurring detection
│       └── anomaly.py          — IQR + Z-score anomaly detection
│
├── data/
│   ├── sample/             — Synthetic demo CSV files
│   ├── raw/                — Uploaded files (gitignored)
│   └── processed/          — Processed data (gitignored)
│
├── database/
│   └── arthalens.db        — SQLite database (gitignored)
│
├── tests/
│   ├── test_phase1.py           — 88 ingestion/DB tests
│   ├── test_phase2.py           — 88 analytics/detection tests
│   ├── test_phase3.py           — 84 hardening/edge-case tests
│   ├── test_stage1_bugfixes.py  — 24 Stage 1 regression tests
│   └── test_stabilization.py    — 49 stabilization & final QA regression tests
│
├── docs/                   — Project documentation
└── assets/
    ├── style.css           — Responsive ArthaLens light theme
    └── arthalens.svg       — Application icon
```

---

## Installation

### Prerequisites
- **Python 3.9 or higher** (tested on 3.9.6 macOS and 3.13 Windows 11)
- pip (bundled with Python)

### 1. Clone or copy the project

```bash
# If cloning from repository:
git clone <repo_url>
cd ARTHALENS
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

Or install the core packages directly:

```bash
pip install streamlit plotly pandas numpy scipy openpyxl pytest
```

> **Windows users:** Use `python` and `pip` (not `python3`/`pip3`) unless you have explicitly aliased them. No additional system packages are required.

### 3. Run the application

```bash
# From inside the project directory:
python3 -m streamlit run app.py
```

**Windows (PowerShell):**
```powershell
# Run from the ARTHALENS project root:
python -m streamlit run app.py
```

> **Note:** `python -m streamlit run app.py` is recommended over `streamlit run app.py` because it uses the Python interpreter from the current virtual environment and avoids PATH issues, particularly on Windows.

The app opens automatically at **http://localhost:8501**. The sidebar shows all 7 pages — click any page to navigate directly. The database filename and its existing override environment variable are retained for backward compatibility.

---

## Running Tests

```bash
cd ARTHALENS
python -m pytest tests/ -v
```

Expected output: **333 passed**

---

## Dataset Provenance and License

The sample datasets in `data/sample/` are sourced from:

- Repository: `abhiminav/personal-finance-intelligence` (GitHub)
- Status: Explicitly labelled as **synthetic/anonymized** data in the repository README
- Currency: Indian Rupee (INR)
- Coverage: October 2025 – September 2026 (12 months)
- Users: 3 pseudonymous synthetic users

**No real personal financial data is included in this repository.**

The Mendeley secondary dataset was not integrated (access issues during development).

---

## Database Storage

- **Location:** `ARTHALENS/database/arthalens.db`
- **Engine:** SQLite 3
- **Tables:** users, categories, data_sources, upload_batches, transactions, merchant_rules, recurring_payments, anomaly_results, category_corrections
- **Size:** ~1.7 MB with sample data

The database file is excluded from Git via `.gitignore`.

---

## Data Processing Pipeline

```
Input CSV/XLSX
→ Format detection (Bank A / Bank B / Bank C / generic)
→ Column mapping (flexible: Debit/Credit or single Amount+Dr/Cr)
→ Validation (date, amount, description)
→ Cleaning (description normalization, payment method detection)
→ Merchant normalization (90+ regex rules, gateway-prefix handling)
→ SHA-256 deduplication fingerprint
→ SQLite storage
→ 18-category rule-based classification
→ Recurring payment detection (monthly-bucket + weekly-interval)
→ Anomaly detection (IQR per-category + global, Z-score)
```

---

## Categorization

18 categories implemented:
Food & Dining · Groceries · Transportation · Shopping · Housing & Rent ·
Utilities · Healthcare · Education · Entertainment · Travel · Subscriptions ·
Personal Care · Investments · Transfers · Refunds · Salary & Income ·
Cash Withdrawals · Other

Rules use regex matching on transaction descriptions, merchant names, and payment methods. Users can manually correct categories via the Transaction Explorer page.

---

## Recurring Payment Detection

Two-tier algorithm:
1. **Monthly-bucket (Tier 1):** merchant appears in ≥3 distinct months with CV of minimum monthly amounts ≤ 0.3
2. **Weekly-interval (Tier 2):** first occurrence per week, median interval 7–10 days, CV ≤ 0.5

---

## Anomaly Detection

1. **Per-category IQR:** flags transactions where amount > Q3 + 1.5×IQR within their category
2. **Per-category Z-score:** flags transactions with Z ≥ 3.0 within their category
3. **Global IQR:** detects cross-category outliers; excludes recurring transactions to prevent false positives

Anomalies are labelled High/Medium/Low priority and can be acknowledged by the user.

---

## Tests and Results

| Test file | Tests | Status |
|-----------|-------|--------|
| test_phase1.py | 88 | ✅ All pass |
| test_phase2.py | 88 | ✅ All pass |
| test_phase3.py | 84 | ✅ All pass |
| test_stage1_bugfixes.py | 24 | ✅ All pass |
| test_stabilization.py | 49 | ✅ All pass |
| **Total** | **333** | **✅ All pass** |

Financial calculations verified manually (e.g., user_001: 12 × ₹35,000 = ₹4,20,000 income ✅).

---

## Limitations

1. No real authentication — all users are demo profiles
2. Only INR currency supported (no currency mixing)
3. No PDF statement extraction
4. No direct bank API integration
5. Anomaly detection requires ≥3 transactions per category for statistical validity
6. Next expected payment dates are estimates only (based on median interval)

---

## Future Enhancements

- Real user authentication (OAuth/SSO)
- Multi-currency support with conversion
- PDF bank statement parsing
- Budget management with alerts
- K-Means customer segmentation
- Forecasting (ARIMA or Prophet)
- PostgreSQL migration for production scale

---

## Demo Users

| User ID | Source File | Transactions | Period |
|---------|-------------|-------------|--------|
| user_001 | bank_a_user_001.csv | 471 | Oct 2025 – Sep 2026 |
| user_002 | bank_b_user_001.csv | 471 | Oct 2025 – Sep 2026 |
| user_003 | synthetic_12_month_statement.csv | 2,393 | Oct 2025 – Sep 2026 |

All demo users are **synthetic** — no real personal data.

---

## Release History

| Tag | Description |
|-----|-------------|
| v1.0 | Phase 5 Final Release — 7-page dashboard complete, 259 tests |
| v1.1.0 | Stage 1 bugfixes — BUG-001/003/004/005/009 resolved, 315 tests |
| v1.1.1 | Final QA — README corrections, production DB cleanup, 315 tests |
| **latest** | **Stabilization — navigation fix (Streamlit 1.45 compatibility), 333 tests** |

---

## Current Status

- **Version:** v1.1.1 (latest commit on `main`)
- **Tests:** 333 / 333 passing
- **Database:** 3,335 synthetic transactions, `integrity_check = ok`
- **Navigation:** Uses `st.navigation()` with `expanded=True` for Streamlit 1.45+ compatibility
- **Demo-ready:** ✅ All 7 pages load and navigate correctly
