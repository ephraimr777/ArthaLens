# ARTHALENS — Project Plan

**Project:** ARTHALENS — Multi-User Financial Transaction Intelligence & Spending Analytics Platform  
**Type:** Academic / Demonstration Project  
**Language:** Python 3.9+  
**Status:** ✅ COMPLETE — v1.1.1  
**Tests:** 333 / 333 passing  
**Database:** 3,335 synthetic transactions, `integrity_check = ok`

---

## Overview

ARTHALENS is an end-to-end financial analytics platform that ingests Indian bank and UPI transaction exports (CSV/XLSX), automatically categorises every transaction, detects recurring payments and spending anomalies, and presents insights through a 7-page interactive Streamlit dashboard.

The project was developed in six sequential phases, followed by a stabilization pass and final QA. Each phase built on the previous one — no phase was started until the prior phase's tests were green.

---

## Architecture

```
CSV / XLSX Upload
      ↓
  Ingestion  (column mapping, validation, SHA-256 dedup)
      ↓
  Cleaning   (merchant normalization, payment method detection)
      ↓
  Categorization  (18-category rule engine + manual corrections)
      ↓
  SQLite Database  (arthalens.db — 9 tables)
      ↓
  Analytics  (income / expenses / savings / monthly trends)
      ↓
  Detection  (recurring payments · IQR + Z-score anomaly detection)
      ↓
  Streamlit Dashboard  (7 pages · Plotly charts · INR formatting)
```

---

## Phase 0 — Planning and Architecture

**Status:** [x] done

### Intent
Establish the project scope, choose the dataset, define the database schema, and decide the technology stack before writing any production code.

### Expected Outcomes
- Dataset selected and provenance confirmed
- SQLite schema designed (users, categories, transactions, etc.)
- Technology stack agreed
- Folder structure created

### Decisions Made
- **DEC-001:** Use `synthetic_12_month_statement.csv` (2,393 rows, 12 months, INR) as primary demo dataset, supplemented by `bank_a_user_001.csv` and `bank_b_user_001.csv` for multi-format and multi-user testing. All data is explicitly synthetic.
- **DEC-002:** INR-only. No currency conversion. Mixed-currency uploads produce a warning.
- **DEC-003:** Three pseudo-users — `user_001` (Bank A format), `user_002` (Bank B format), `user_003` (12-month synthetic).
- **DEC-004:** Deduplication via SHA-256 of `user_id + source_file + date + description + amount` with UNIQUE constraint on `source_fingerprint`.

### Relevant Files
- `docs/decisions.md` — DEC-001 through DEC-004
- `data/sample/` — four synthetic CSV files

---

## Phase 1 — Database, Ingestion and Cleaning

**Status:** [x] done  
**Tests:** 88 / 88 passing (`tests/test_phase1.py`)

### Intent
Build the SQLite schema, implement CSV/XLSX ingestion for three bank formats, clean and normalise transaction descriptions, and deduplicate uploads using SHA-256 fingerprints.

### Expected Outcomes
- 9-table SQLite schema initialised by `initialize_database()`
- Bank A (Debit/Credit columns), Bank B (single Amount + Dr/Cr flag), Bank C (complex multi-row headers) all ingestible
- Merchant names normalised from raw UPI/gateway strings
- Duplicate uploads produce zero new insertions
- 88 automated tests cover all ingestion paths

### Key Modules
| Module | Responsibility |
|--------|---------------|
| `src/utils/database.py` | Schema DDL, `get_connection()` (FK=ON, WAL mode), `initialize_database()` |
| `src/ingestion/column_mapper.py` | Detect bank format, map source columns to canonical fields |
| `src/ingestion/loader.py` | Parse CSV/XLSX bytes into DataFrames |
| `src/ingestion/validator.py` | Row-level validation (date, amount, description) |
| `src/ingestion/pipeline.py` | End-to-end ingestion orchestrator (`ingest_file()`) |
| `src/cleaning/cleaner.py` | Uppercase/strip descriptions, detect payment method |
| `src/cleaning/merchant_normalizer.py` | 90+ regex rules for UPI/gateway extraction |
| `src/cleaning/deduplicator.py` | SHA-256 fingerprint generation and duplicate marking |

### Schema Tables
`users` · `categories` · `data_sources` · `upload_batches` · `transactions` · `merchant_rules` · `recurring_payments` · `anomaly_results` · `category_corrections`

---

## Phase 2 — Financial Intelligence Engine

**Status:** [x] done  
**Tests:** 88 / 88 passing (`tests/test_phase2.py`)  
**Cumulative tests:** 176

### Intent
Implement the 18-category rule engine, financial calculations (income / expenses / savings), recurring payment detection, and IQR + Z-score anomaly detection. Support manual category corrections with a full audit trail.

### Expected Outcomes
- Every transaction classified into one of 18 categories
- Transfers excluded from both income and expense totals
- Recurring payment groups identified using monthly-bucket and weekly-interval algorithms
- Anomalous transactions flagged with detection method and statistical evidence
- Manual corrections write `is_manual_override = 1` and are never overwritten by the auto-categoriser

### Key Modules
| Module | Responsibility |
|--------|---------------|
| `src/categorization/categorizer.py` | 18-category rule engine; `apply_categories_to_db()` |
| `src/categorization/manual_correction.py` | User corrections; audit trail in `category_corrections` |
| `src/analytics/financial.py` | `financial_overview()`, `monthly_summary()`, `category_spending()` |
| `src/analytics/multiuser.py` | `all_users_overview()`, `per_user_summary()` |
| `src/detection/recurring.py` | Tier-1 (monthly-bucket, CV ≤ 0.3) + Tier-2 (weekly-interval) detection |
| `src/detection/anomaly.py` | Per-category IQR, per-category Z-score, global IQR |

### 18 Categories
| Type | Categories |
|------|-----------|
| expense | Food & Dining · Groceries · Transportation · Shopping · Housing & Rent · Utilities · Healthcare · Education · Entertainment · Travel · Subscriptions · Personal Care · Investments · Cash Withdrawals · Other |
| income | Salary & Income · Refunds |
| transfer | Transfers |

### Verified Financial Figures
| User | Income | Expenses | Net Savings | Savings Rate |
|------|--------|----------|-------------|-------------|
| user_001 | ₹4,20,000 | ₹3,38,125 | ₹81,875 | 19.5% |
| user_002 | ₹4,20,000 | ₹3,38,125 | ₹81,875 | 19.5% |
| user_003 | ₹35,64,000 | ₹29,19,356 | ₹6,44,644 | 18.1% |

---

## Phase 3 — Validation and Hardening

**Status:** [x] done  
**Tests:** 84 / 84 passing (`tests/test_phase3.py`)  
**Cumulative tests:** 260

### Intent
Fix all categorization gaps that left transactions in "Other", improve UPI/gateway-prefix merchant extraction, harden anomaly detection against recurring false positives, and verify multi-user data isolation.

### Expected Outcomes
- 0 transactions in "Other" category (down from 325 / 9.7%)
- 89.6% merchant name coverage (346 NULL = only Transfers/P2P — correct)
- Global IQR excludes `is_recurring=1` transactions to eliminate false positives
- Anomaly count reduced from 275 → 205 for user_003 (8.8%)
- Multi-user queries confirmed: 0 cross-contamination between users
- VI word-boundary fix (`\bVI\b`) stops Vodafone Idea matching "VIKAS JAIN"

### Issues Fixed
| ID | Description |
|----|------------|
| KI-R01 | 325 "Other" transactions — 5 root causes found and fixed |
| KI-R02 | 275 anomalies with recurring false positives — global IQR now excludes `is_recurring=1` |
| KI-R03 | `VI` regex matching VIKAS JAIN — fixed with word boundary |
| KI-003 | Gateway prefix gaps — 26 `GATEWAY*MERCHANT` rules, 16 UPI-slash rules, 14 UPI-dash rules |

---

## Phase 4 — Streamlit Dashboard

**Status:** [x] done  
**Tests:** 260 / 260 cumulative (all prior tests still passing)

### Intent
Build a polished 7-page Streamlit dashboard presenting all analytics to the end user. Each page focuses on a single domain and reads live from the SQLite database — no hardcoded values.

### Expected Outcomes
- All 7 pages load, render charts, and display live DB values
- Sidebar user selector updates all pages simultaneously via `st.session_state`
- Manual category correction persists to DB and survives page refresh
- File upload validates format, size, and duplicates before inserting
- CSV export works from Transaction Explorer

### Pages Built
| Page | File | Purpose |
|------|------|---------|
| 1 Executive Overview | `pages/1_Executive_Overview.py` | KPIs, monthly trends, category donut, top merchants, anomaly alerts |
| 2 Personal Analytics | `pages/2_Personal_Analytics.py` | Monthly charts, category breakdown, payment methods, MoM comparison |
| 3 Transaction Explorer | `pages/3_Transaction_Explorer.py` | Search, filter, manual correction, CSV export |
| 4 Recurring Payments | `pages/4_Recurring_Payments.py` | Groups, frequency, estimated next payment (labelled "(est.)") |
| 5 Anomaly Insights | `pages/5_Anomaly_Insights.py` | IQR/Z-score results, severity badges, acknowledge button |
| 6 Multi-User Insights | `pages/6_MultiUser_Insights.py` | 3-user side-by-side comparison |
| 7 Data Management | `pages/7_Data_Management.py` | Upload, format detection, dedup, import history, safe deletion |

### Supporting Files
- `app.py` — entry point; `st.navigation()` with `expanded=True` (Streamlit 1.45+ compatible)
- `assets/style.css` — ArthaLens responsive light theme
- `.streamlit/config.toml` — `base="light"`, `primaryColor="#087F75"`
- `src/utils/ui_helpers.py` — `fmt_inr()`, `fmt_pct()`, `plotly_layout()`, `load_css()`

---

## Phase 5 — Documentation and Git Initialization

**Status:** [x] done  
**Tests:** 284 / 284 (259 prior + 25 Stage 1 regression tests)  
**Git tag:** `v1.0`

### Intent
Create all required documentation, initialize the Git repository, verify the production database, and produce a demo walkthrough. Fix stale financial figures in docs.

### Documents Created / Updated
| File | Contents |
|------|---------|
| `README.md` | Installation, architecture, features, test results, limitations |
| `docs/handover.md` | Phase-by-phase summary for recipient |
| `docs/known_issues.md` | Active and resolved known issues |
| `docs/decisions.md` | DEC-001 through DEC-023 technical decisions |
| `docs/project_master_status.md` | Verified financial figures from production DB |
| `docs/phase_reports.md` | Per-phase completion records |
| `reports/demo_walkthrough.md` | 13-step demo walkthrough |
| `docs/demo_guide.md` | Academic demonstration guide (Q&A, limitations) |

### Git History
```
51d90c8  Phase 5 Final Release — ARTHALENS v1.0
```

---

## Stage 1 — Critical Bug Fixes

**Status:** [x] done  
**Tests:** 315 / 315 (284 prior + 23 new regression tests in `tests/test_stage1_bugfixes.py` + 8 updated in test_phase3)  
**Git tag:** `v1.1.0`

### Intent
Resolve all five critical and high-priority bugs identified in the independent technical audit conducted after Phase 5.

### Bugs Fixed
| ID | Severity | Description | File |
|----|---------|-------------|------|
| BUG-001 | Critical | `is_manual_override` missing from `_DDL_TRANSACTIONS` — fresh deployment crashed | `src/utils/database.py` |
| BUG-002 | Critical (doc) | FK enforcement confirmed correct — all connections via `get_connection()` with FK=ON; docstring updated | `src/utils/database.py` |
| BUG-003 | High | Data deletion omitted `category_corrections`; non-atomic | `pages/7_Data_Management.py` |
| BUG-004 | High | Recurring detection flagged ALL merchant transactions as `is_recurring=1` — large orders excluded from anomaly detection | `src/detection/recurring.py` |
| BUG-005 | High | `apply_categories_to_db()` skipped all pre-categorised rows, not just manual ones | `src/categorization/categorizer.py` |
| BUG-009 | Medium | "Max 50 MB" was display-only; no programmatic enforcement | `pages/7_Data_Management.py` |

### Key Fix — BUG-004 (Recurring Detection)
The old algorithm set `is_recurring=1` on **all** transactions from a recurring merchant. The fix sets it only on the **minimum-amount transaction per calendar month** (the subscription-charge proxy). Pure subscription merchants (1 txn/month, e.g. Netflix) are unaffected. Variable-order merchants (e.g. Domino's) now have their large individual orders detectable by anomaly detection.

```
git commit d541407  Stage 1 bugfixes — BUG-001/003/004/005/009
```

---

## Stabilization Phase — Reliability and QA Improvements

**Status:** [x] done  
**Tests:** 333 / 333 (315 prior + 18 new tests in `tests/test_stabilization.py`)  
**Git tag:** `v1.1.1`

### Intent
Add the UNIQUE constraint on `anomaly_results`, add comprehensive dashboard page tests, verify BUG-012 (recurring next-payment calculation), confirm BUG-008 (atomic deletion), and fix the README.

### Work Completed
| ID | Fix |
|----|-----|
| BUG-011 | Added `UNIQUE(transaction_id, user_id)` to `anomaly_results` DDL + `idx_anomaly_unique` UNIQUE index; migration in `initialize_database()` |
| BUG-007 | Added `TestBug007DashboardPageImports` class — all 7 pages syntax/compile-checked; src module imports verified |
| BUG-012 | Verified correct — `_estimate_next()` in Page 4 uses `last_date + median_interval_days`, advances past today, labelled "(est.)" |
| BUG-008 | Confirmed mitigated — Page 7 deletion is already atomic (`with conn:` block including all 4 child tables) |
| README | Fixed broken `> Note:` block; corrected table count (8→9); updated test file listing |
| DB cleanup | Removed accidental `qa_tmp` user inserted during QA field-discovery (3,335 transactions confirmed restored) |

### Additional Final-Verification Fixes (v1.1.1)
| ID | Fix |
|----|-----|
| BUG-014 | `get_db_path()` with `ARTHALENS_DB_PATH` env override — consistent DB path across all pages |
| BUG-015 | Plotly charts rendered "undefined" when `title=""` — fixed to pass `dict(text="")` |
| BUG-016 (historical) | Original dark-theme `st.metric` contrast fix; superseded by the current responsive light theme |
| BUG-017 | Excel uploads logged as "csv" — fixed to log as "xlsx" |

```
git commit 9f532d2  Stabilization phase — BUG-011 + BUG-007 tests
git commit 7e8a24a  Final QA — README corrections + production DB cleanup
```

### Navigation Fix (Streamlit 1.45+ Compatibility)
Streamlit 1.45 changed multi-page navigation — the auto-detected `pages/` folder renders in a collapsed dropdown (`expanded=False` by default). Added explicit `st.navigation()` call in `app.py` with `expanded=True` so all 7 pages are always visible in the sidebar.

---

## Final State

### Test Results
| File | Tests | Status |
|------|-------|--------|
| `tests/test_phase1.py` | 88 | ✅ All pass |
| `tests/test_phase2.py` | 88 | ✅ All pass |
| `tests/test_phase3.py` | 84 | ✅ All pass |
| `tests/test_stage1_bugfixes.py` | 24 | ✅ All pass |
| `tests/test_stabilization.py` | 49 | ✅ All pass |
| **Total** | **333** | **✅ All pass** |

### Production Database
| Metric | Value |
|--------|-------|
| Transactions | 3,335 |
| `PRAGMA integrity_check` | ok |
| FK violations | 0 |
| NULL categories | 0 |
| Duplicate fingerprints | 0 |
| Anomalies | 243 |
| Recurring groups | 43 |
| Backups | `arthalens_backup_phase5.db`, `arthalens_backup_stage1.db` |

### Git Tags
| Tag | Commit | Description |
|-----|--------|-------------|
| `v1.0` | `51d90c8` | Phase 5 Final Release |
| `v1.1.0` | `d541407` | Stage 1 bugfixes |
| `v1.1.1` | `7e8a24a` | Final QA |

### Known Limitations
1. **No authentication** — demo profiles only; not for real financial data without OAuth/SSO
2. **INR only** — no multi-currency support
3. **SQLite** — not suitable for concurrent production use
4. **No PDF parsing** — only CSV and XLSX supported
5. **7 of 18 categories have no demo transactions** — Healthcare, Education, Entertainment, Travel, Refunds, Cash Withdrawals, Other (rules exist; synthetic dataset does not exercise them)
6. **Estimated next payment** — prediction from median interval, not bank-confirmed

### How to Run
```bash
cd ARTHALENS
pip install -r requirements.txt
python -m streamlit run app.py
# Opens at http://localhost:8501
# Select user_003 for the richest 12-month demo experience
```

---

## Future Enhancements (Out of Scope)

- Real user authentication (OAuth/SSO)
- Multi-currency support with live conversion rates
- PDF bank statement parsing
- Budget management with alerts
- K-Means customer segmentation
- Forecasting (ARIMA or Prophet)
- PostgreSQL migration for production concurrency
- `ON DELETE CASCADE` on FK relationships (replace manual delete ordering)
- `src/reporting/` module (PDF/Excel report generation)
