# ARTHALENS Phase Reports

> Historical note: the Phase 0 paths below record the macOS workspace as it existed on 2026-12-02. They are not current launch instructions or the current Windows workspace location.

---

## Phase 0 — Workspace Inspection, Dataset Audit, Architecture
**Date:** 2026-12-02  
**Status:** COMPLETE — Awaiting approval to start Phase 1

### Work Completed
1. Verified workspace: current directory `/Users/chethanhs/ARTHALENS` (workspace root is `/Users/chethanhs/ARTHALENS`)
2. Parent directory: `/Users/chethanhs/`
3. ARTHALENS folder: already existed, was empty — no conflicts
4. Created complete folder structure (config/, data/raw/, data/processed/, data/sample/, database/, src/*, tests/, docs/, assets/, reports/)
5. Verified Python 3.9.6, Pandas 2.3.3, NumPy 1.26.4, SciPy 1.13.1, Pytest 8.4.2 installed
6. Identified missing: Streamlit, Plotly, openpyxl (required for Phase 1)
7. Audited primary dataset: `abhiminav/personal-finance-intelligence` — 4 CSV sample files
8. Downloaded all 4 sample files to `data/sample/`
9. Performed detailed data audit (column names, types, record counts, date ranges, missing values)
10. Investigated PRATIK-018 UPI dataset — decided not to integrate (reasons in DEC-001)
11. Investigated Mendeley secondary dataset — inaccessible, not needed
12. Designed canonical transaction schema
13. Designed application architecture
14. Documented all decisions, known issues, schema

### Files Created
- `docs/requirement_tracker.md`
- `docs/decisions.md`
- `docs/known_issues.md`
- `docs/project_master_status.md`
- `docs/phase_reports.md` (this file)
- `docs/handover.md`
- `data/sample/bank_a_user_001.csv` (22KB, 471 rows, downloaded)
- `data/sample/bank_b_user_001.csv` (27KB, 471 rows, downloaded)
- `data/sample/bank_c_user_001.csv` (1.6KB, ~20 rows, downloaded)
- `data/sample/synthetic_12_month_statement.csv` (114KB, 2393 rows, downloaded)
- Folder structure: config/, database/, src/*, tests/, assets/, reports/

### Database Changes
None — not yet started.

### Commands Executed
- `mkdir -p` for full folder structure
- `curl` to download datasets
- Python scripts to audit dataset schemas and row counts

### Tests Executed
None — no code to test yet.

### Known Errors / Warnings
- Streamlit, Plotly, openpyxl not installed (KI-001, KI-002)
- bank_c non-standard header (KI-003)
- Dataset license not explicitly stated (KI-005)

### Remaining Requirements
All P1 requirements — not started.

### Risks
- 50-credit budget tight for a full implementation
- Python 3.9.6 is older; Streamlit latest may require Python ≥ 3.10 (must verify)
- bank_c CSV header has metadata rows before data — special handling needed

### Recommended Next Action
Approve Phase 0, then start Phase 1:
1. Install Streamlit, Plotly, openpyxl
2. Create database schema
3. Build ingestion module
4. Build cleaning module
5. Build duplicate detection
6. Run Phase 1 tests

---

## Phase 1 — Ingestion, Cleaning, Validation, Database
**Date:** 2026-12-02  
**Status:** COMPLETE — Awaiting approval to start Phase 2

### Work Completed
1. Verified Python 3.9.6 compatibility — latest Streamlit 1.45.1 supports 3.9+
2. Installed: streamlit==1.45.1, plotly==5.24.1, openpyxl==3.1.5
3. Created `requirements.txt` and `.gitignore`
4. Created all `__init__.py` files for module structure
5. Built `src/utils/database.py`: 8 tables, 9 indexes, 18 seed categories, parameterized SQL, FK enforcement, WAL mode
6. Built `src/ingestion/column_mapper.py`: Bank A/B/C format profiles, auto-detection, validation
7. Built `src/ingestion/loader.py`: CSV/XLSX with Bank C non-standard header fix (pre-scan header row + on_bad_lines='skip')
8. Built `src/ingestion/validator.py`: multi-format date parsing, amount parsing, Dr/Cr flag handling, error accumulation
9. Built `src/cleaning/cleaner.py`: description cleaning, payment method detection
10. Built `src/cleaning/merchant_normalizer.py`: 90+ regex rules, P2P detection, category hints
11. Built `src/cleaning/deduplicator.py`: SHA-256 source-aware fingerprints, intra-batch + DB-level dedup
12. Built `src/ingestion/pipeline.py`: end-to-end orchestration, ImportResult dataclass
13. Wrote `tests/test_phase1.py`: 88 tests covering all modules
14. Fixed Bank C CSV loader bug (inconsistent column count in metadata rows)
15. All 88 tests pass
16. Loaded production database: 3,335 transactions across 3 users

### Files Created
- `requirements.txt`
- `.gitignore`
- `src/__init__.py` and all subpackage `__init__.py` files
- `src/utils/database.py`
- `src/ingestion/column_mapper.py`
- `src/ingestion/loader.py`
- `src/ingestion/validator.py`
- `src/ingestion/pipeline.py`
- `src/cleaning/cleaner.py`
- `src/cleaning/merchant_normalizer.py`
- `src/cleaning/deduplicator.py`
- `tests/test_phase1.py`
- `database/arthalens.db` (production database)

### Files Modified
- `src/ingestion/loader.py` — fixed Bank C tokenization error (on_bad_lines='skip' + pre-scan header)
- `docs/requirement_tracker.md` — updated P1-A1 through P1-D5 to VERIFIED
- `docs/project_master_status.md` — Phase 1 COMPLETE
- `docs/known_issues.md` — KI-001, 002, 003 RESOLVED; KI-007, 008 added

### Database Changes
- Database created at `database/arthalens.db`
- 8 tables: users, categories, data_sources, upload_batches, transactions, merchant_rules, recurring_payments, anomaly_results
- 9 indexes created
- 18 categories seeded
- 3 users imported (user_001, user_002, user_003)
- 3,335 transactions loaded

### Commands Executed
```
pip3 install streamlit==1.45.1 plotly==5.24.1 openpyxl==3.1.5
python3 -m pytest tests/test_phase1.py -v
```

### Actual Test Results
```
88 passed in 1.37s  (0 failed, 0 warnings)
```
Test breakdown:
- TestDatabaseInit: 8/8 passed
- TestColumnMapper: 9/9 passed
- TestLoader: 11/11 passed
- TestValidator: 12/12 passed
- TestCleaner: 11/11 passed
- TestMerchantNormalizer: 14/14 passed
- TestDeduplicator: 8/8 passed
- TestPipeline: 15/15 passed

### Known Issues / Warnings
- KI-007: bank_c footer rows produce 2 invalid rows per import (expected/accepted)
- KI-008: bank_a and bank_b have same underlying data (expected for sample files)

### Remaining Requirements (Phase 2 targets)
- P1-C2: Rule-based categorization (18 categories)
- P1-C3: Separate income from expenses
- P1-C4/C5: Unknown preservation, manual correction
- P1-E1–E6: Financial analytics
- P1-F1–F2: Recurring payment detection
- P1-G1–G3: Anomaly detection
- P1-H1–H3: Multi-user analytics

---

## Phase 2 — Financial Intelligence Engine
**Date:** 2026-12-02  
**Status:** COMPLETE — Awaiting approval to start Phase 3

### Work Completed
1. Part A verification: 0 cross-user fingerprint collisions, all 3,335 transactions valid
2. Bank C independently verified: 10 valid transactions, 2 footer rows correctly rejected
3. User isolation confirmed at both SQL and application logic level
4. `src/categorization/categorizer.py` — 18-category rule engine with priority pipeline
5. Fixed categorizer priority: merchant patterns now beat generic P2P heuristic
6. `src/categorization/manual_correction.py` — user corrections with audit trail
7. `src/analytics/financial.py` — income/expense/cashflow/MoM/category/merchant analytics
8. `src/analytics/multiuser.py` — per-user and aggregate analytics
9. `src/detection/recurring.py` — two-tier (monthly-bucket + weekly-interval) detection
10. `src/detection/anomaly.py` — IQR + Z-score detection with per-category and global passes
11. `tests/test_phase2.py` — 88 tests with manually calculated expected values
12. All 176 tests (Phase 1 + Phase 2) passing
13. Production DB updated with all categories, recurring and anomaly results

### Files Created
- `src/categorization/categorizer.py`
- `src/categorization/manual_correction.py`
- `src/analytics/financial.py`
- `src/analytics/multiuser.py`
- `src/detection/recurring.py`
- `src/detection/anomaly.py`
- `tests/test_phase2.py`

### Files Modified
- `src/categorization/categorizer.py` — fixed P2P/merchant priority order
- `src/detection/recurring.py` — rewrote with two-tier monthly-bucket algorithm
- `src/detection/anomaly.py` — changed Z >= threshold (was >)

### Database Changes
- `category_corrections` table created (manual correction audit trail)
- `is_manual_override` column added to transactions
- All 3,335 transactions categorized
- Recurring: user_001=10, user_002=10, user_003=12 merchants detected
- Anomalies: user_001=56, user_002=56, user_003=275 transactions flagged

### Actual Test Results
```
176 passed in 1.67s   (0 failed, 0 errors, 0 warnings)
```
Phase 2 test breakdown:
- TestCategorizer: 38/38 passed
- TestManualCorrection: 4/4 passed
- TestFinancialAnalytics: 20/20 passed
- TestRecurringDetection: 6/6 passed
- TestAnomalyDetection: 12/12 passed
- TestMultiUserAnalytics: 8/8 passed

### Analytics Verification (user_003, 12-month synthetic)
- Income: ₹35,64,000 (60 salary credits × ₹59,400)
- Expenses: ₹30,74,929
- Net savings: ₹4,89,071 (13.72% savings rate)
- Transfers excluded: ₹2,22,639
- Top category: Housing & Rent (32.8%)
- Recurring detected: 12 merchants (Rent, Gym, BESCOM, Netflix, Spotify, etc.)
- Anomalies: 275 high-spend transactions flagged

### Known Issues
- KI-007: bank_c 2 footer rows rejected — ACCEPTED
- KI-009 (new): 231/2393 transactions for user_003 categorized as 'Other' — these are legitimate unknown merchants in the synthetic data
- Anomaly detection flags 275/2393 transactions for user_003 (11.5%) — expected given large recurring payments like rent (₹31,500) and large shopping bills

---

---

## Phase 3 — Validation & Hardening
**Date:** Phase 3 (continuation of development session)  
**Status:** ✅ COMPLETE — Awaiting approval to start Phase 4

### Work Completed

**Part A — Categorization audit and fixes:**
- Identified 325 transactions (9.7%) stuck in "Other"
- Root causes: gateway-prefixed merchants (PAYTM*, GPAY*, BHIM*), UPI-dash P2P format, INTERNET/BROADBAND descriptions, MCDONALDS* format, VI false match
- Added 19 gateway-prefix rules, 16 UPI-slash-merchant rules, UPI-dash P2P detection, INTERNET/BROADBAND rules, MCDONALDS* pattern
- Fixed `\bVI\b` word boundary for Vodafone Idea telecom pattern
- Result: 0 "Other" transactions (100% classified)

**Part B — Anomaly detection audit and fixes:**
- Identified root cause of high anomaly count (original 275 for user_003 = 11.5%):
  - Global IQR was including `is_recurring=1` transactions (rent ₹31,500, SIP ₹8,500) in its pool
- Fix: Global IQR pass now excludes `is_recurring=1`; per-category IQR still runs on all transactions
- Result: 205 anomalies for user_003 (8.8%) — appropriate and legitimate

**Part C — Recurring payment validation:**
- Verified 10 recurring groups per user_001/002, 12 per user_003
- Confirmed correct merchants: Rent, Gym, BESCOM, Netflix, Domino's, Swiggy, Rapido, YouTube, Spotify, OLA, Uber, SIP/Investments
- Frequencies: 7 monthly + 3 weekly (Domino's, Swiggy, Rapido) for user_003

**Part D — Financial calculation audit:**
- Hand-verified user_001: 12 × ₹35,000 = ₹4,20,000 income ✅
- Expense total ₹3,58,862.58 ✅
- Net ₹61,137.42 ✅
- 41 transfer transactions (₹51,539.67) correctly excluded from expense total ✅

**Part E — Multi-user data integrity:**
- 0 anomaly cross-contamination between users ✅
- 0 duplicate source fingerprints ✅
- 0 NULL category_id transactions ✅

**Part F — test_phase3.py created:**
- 83 tests covering: gateway-prefix categorization, UPI-dash P2P, UPI-slash merchants, McDonald's formats, INTERNET utilities, IQR/Z-score edge cases, recurring exclusion from global IQR, financial calculation correctness, multi-user isolation

**Part G — Full test suite run:**
- Result: **259/259 tests pass** (88 P1 + 88 P2 + 83 P3)
- Zero failures, zero errors

### Files Created
- `tests/test_phase3.py` — 83 new tests

### Files Modified
- `src/categorization/categorizer.py` — gateway-prefix rules, UPI-slash rules, UPI-dash P2P, MCDONALDS*, INTERNET/BROADBAND, \bVI\b fix, \bJIO\b fix
- `src/detection/anomaly.py` — global IQR excludes is_recurring=1
- `database/arthalens.db` — re-categorized all 3,335 transactions, re-ran anomaly detection
- `docs/decisions.md` — DEC-010 through DEC-017
- `docs/known_issues.md` — KI-001 to KI-004 active, KI-R01 to KI-R03 resolved
- `docs/project_master_status.md` — updated with Phase 3 results
- `docs/phase_reports.md` — this entry

### Actual Test Results
```
259 passed in 1.74s
test_phase1.py: 88/88 PASSED
test_phase2.py: 88/88 PASSED
test_phase3.py: 83/83 PASSED
```

### Known Issues
- KI-003: Merchant normalizer not updated with gateway-prefix rules → merchant_name may be NULL for some gateway-prefixed transactions. Category is correct. Fix planned for Phase 4.
- KI-004: Some IMPS/P2A P2P transfers appearing in anomaly results when unusually large — expected behavior per design.

### Remaining Requirements for Phase 4
- P1-I1 through P1-I7: All 7 Streamlit dashboard pages
- KI-003 fix: Update merchant_normalizer.py with gateway-prefix merchant names

### Recommended Next Action
**Historical next action — completed:** Phase 4 delivered the seven-page ArthaLens Streamlit dashboard, subsequently refreshed with the current responsive light design.


---

## Phase 4 — Streamlit Dashboard (Part A: Pre-dashboard Fixes + Dashboard Build)
**Date:** Phase 4 (continuation from Phase 3)
**Status:** ✅ COMPLETE — Awaiting Phase 5 approval

### Work Completed

**Part A — Pre-dashboard fixes:**
1. Resolved KI-003: Updated `src/cleaning/merchant_normalizer.py` with 26 gateway-prefix rules, 16 UPI-slash-merchant rules, 14 UPI-dash-merchant rules, MCDONALDS\*ORDER, INTERNET/BROADBAND, MOBILERECHARGE patterns
2. Expanded `_KNOWN_MERCHANT_KEYWORDS` set (40+ terms) to prevent P2P false-classification of merchants
3. Re-applied merchant names to all 3,335 production DB transactions → 89.6% coverage (346 NULL = P2P transfers only, correct)
4. Verified 0 "Other" category transactions remain
5. Verified anomaly counts: user_001=19, user_002=19, user_003=205 (8.8% rate — documented as acceptable)
6. Confirmed 259/259 tests still pass on Python 3.13 after all Phase 3+4 fixes

**Part B — Dashboard build:**
7. Created `app.py` — entry point with the original dashboard theme, sidebar brand + user selector, DB initialization, quick-stats home
8. Created `assets/style.css` — original theme, later replaced by the responsive ArthaLens design system
9. Created `src/utils/ui_helpers.py` — shared utilities (fmt_inr, fmt_pct, COLORS, plotly_layout, monthly_bar_chart, category_pie_chart, line_trend_chart, empty_state, demo_badge)
10. Created `pages/1_Executive_Overview.py` — 5 KPI cards, monthly income/expense bar chart, category donut chart, top merchants table, payment method chart, recent 10 transactions, recurring payment summary, anomaly alerts
11. Created `pages/2_Personal_Analytics.py` — per-user KPIs, monthly trends, net savings, category pie+table, top merchants, payment methods, MoM comparison, income breakdown
12. Created `pages/3_Transaction_Explorer.py` — search bar, date/category/merchant/payment/type filters, sortable transactions table, CSV export button, manual category correction form with confirmation
13. Created `pages/4_Recurring_Payments.py` — table with merchant/amount/frequency/interval/last date/estimated next payment (labelled as estimate), detection notes, bar chart, re-detect button, correctly isolates by user
14. Created `pages/5_Anomaly_Insights.py` — high/medium/low KPI cards, severity/method/category filters, flagged transactions table, detail expander with IQR/Z-score evidence, acknowledge button (is_anomaly=0 update), distribution histogram, by-category chart
15. Created `pages/6_MultiUser_Insights.py` — user summary table (pseudonymous labels), income/expense comparison bar, aggregate monthly trend, aggregate category table, per-user category comparison, recurring/anomaly summary table
16. Created `pages/7_Data_Management.py` — 4 tabs: (1) Upload CSV/XLSX with preview+validation+import report, (2) Load sample dataset, (3) Import history table, (4) Delete user data with confirmation

**Part C — Verification:**
17. App starts cleanly — HTTP 200 at localhost:8501, no startup errors
18. All pages pass syntax check (`python -c "import ast; ast.parse(...)"`  for all 7 pages)
19. All module imports work without errors
20. Analytics functions verified against live DB (user_001: income=₹4,20,000, expenses=₹3,38,125; user_003: income=₹35,64,000)

### Files Created
- `app.py`
- `assets/style.css`
- `src/utils/ui_helpers.py`
- `pages/1_Executive_Overview.py`
- `pages/2_Personal_Analytics.py`
- `pages/3_Transaction_Explorer.py`
- `pages/4_Recurring_Payments.py`
- `pages/5_Anomaly_Insights.py`
- `pages/6_MultiUser_Insights.py`
- `pages/7_Data_Management.py`
- `README.md` (complete with installation, architecture, features, limitations)
- `.gitignore`

### Files Modified
- `src/cleaning/merchant_normalizer.py` — gateway-prefix rules, UPI-slash/dash, expanded known merchants
- `database/arthalens.db` — merchant names re-applied to all transactions
- `docs/*.md` — all 6 documentation files updated to Phase 4 status

### Actual Test Results
```
259 passed in 12.35s
test_phase1.py:  88/88  PASSED
test_phase2.py:  88/88  PASSED
test_phase3.py:  83/83  PASSED
```
Platform: Windows 10, Python 3.13, pytest 9.2.0

### Known Issues
- KI-001: user_003 anomaly rate 8.8% — accepted (appropriate for 2,393-row diverse dataset)
- KI-002: user_001/002 identical underlying data — expected by dataset design
- KI-003: RESOLVED in Phase 4
- KI-004: Large IMPS/P2A P2P transfers in anomaly list when unusually large — expected behavior, documented in UI

### Remaining for Phase 5
- README.md review and final polish
- Git initialization and commit
- Demo walkthrough document
- Final requirement tracker sign-off
- Final handover document

---
