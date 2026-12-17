# ARTHALENS Requirement Tracker

Last updated: v1.1.1 — Final Verification Complete (333/333 tests passing)

---

## P1 — MANDATORY REQUIREMENTS

| ID | Description | Priority | Status | Files | Test Evidence | Known Issues | Completion |
|----|-------------|----------|--------|-------|---------------|--------------|------------|
| P1-A1 | CSV ingestion with column detection and mapping | P1 | VERIFIED | src/ingestion/loader.py, column_mapper.py | test_load_bank_a_csv_from_file, test_load_bank_b_csv_from_file | — | 2026-12-02 |
| P1-A2 | XLSX ingestion | P1 | VERIFIED | src/ingestion/loader.py | test_load_xlsx_from_bytes, test_xlsx_import | — | 2026-12-02 |
| P1-A3 | Public dataset import (sample CSVs) | P1 | VERIFIED | src/ingestion/pipeline.py | test_all_three_sample_users_isolated | — | 2026-12-02 |
| P1-A4 | Date parsing (multiple formats) | P1 | VERIFIED | src/ingestion/validator.py | test_multiple_date_formats_accepted | — | 2026-12-02 |
| P1-A5 | Debit/credit column parsing | P1 | VERIFIED | src/ingestion/validator.py | test_valid_debit_row, test_valid_credit_row | — | 2026-12-02 |
| P1-A6 | Currency preservation (INR) | P1 | VERIFIED | src/ingestion/validator.py | Hardcoded INR default | — | 2026-12-02 |
| P1-A7 | Amount validation | P1 | VERIFIED | src/ingestion/validator.py | test_missing_amount_flagged, test_zero_amount_flagged | — | 2026-12-02 |
| P1-A8 | Validation error messages | P1 | VERIFIED | src/ingestion/validator.py | test_missing_date_flagged, test_missing_description_flagged | — | 2026-12-02 |
| P1-B1 | Missing-value handling | P1 | VERIFIED | src/ingestion/validator.py | test_multiple_rows_mixed_valid_invalid | — | 2026-12-02 |
| P1-B2 | Date normalization to ISO8601 | P1 | VERIFIED | src/ingestion/validator.py | test_multiple_date_formats_accepted | — | 2026-12-02 |
| P1-B3 | Amount normalization | P1 | VERIFIED | src/ingestion/validator.py | test_amount_with_commas_accepted | — | 2026-12-02 |
| P1-B4 | Merchant normalization via regex | P1 | VERIFIED | src/cleaning/merchant_normalizer.py | test_blinkit, test_swiggy, test_netflix, +11 more | — | 2026-12-02 |
| P1-B5 | Text cleaning | P1 | VERIFIED | src/cleaning/cleaner.py | test_clean_description_strips_noise | — | 2026-12-02 |
| P1-B6 | Duplicate detection and prevention | P1 | VERIFIED | src/cleaning/deduplicator.py | test_reimport_produces_zero_insertions, test_mark_duplicates_* | — | 2026-12-02 |
| P1-B7 | Debit/credit standardization | P1 | VERIFIED | src/ingestion/validator.py | test_valid_debit_row, test_bank_c_dr_cr_flag | — | 2026-12-02 |
| P1-C1 | Merchant normalization rules (regex/keyword) | P1 | VERIFIED | src/cleaning/merchant_normalizer.py | 14 merchant normalizer tests | — | 2026-12-02 |
| P1-C2 | Rule-based transaction categorization (18 categories) | P1 | VERIFIED | src/categorization/categorizer.py | test_categorizer_*, test_gateway_prefix_*, test_upi_* (171 tests total) | — | Phase 3 |
| P1-C3 | Separate income from expenses | P1 | VERIFIED | src/categorization/categorizer.py | test_is_income, test_transfers_excluded_from_* | — | Phase 2 |
| P1-C4 | Preserve unknown classifications (0 Other) | P1 | VERIFIED | src/categorization/categorizer.py | 0 Other transactions in production DB | KI-003 partial | Phase 3 |
| P1-C5 | Manual category correction support | P1 | VERIFIED | src/categorization/manual_correction.py | test_apply_manual_correction, test_audit_trail_created | — | Phase 2 |
| P1-D1 | SQLite database with 9 core tables (incl. `category_corrections`) | P1 | VERIFIED | src/utils/database.py | test_all_tables_created, TestBug013CategoryCorrectionsSchema | — | 2026-12-03 |
| P1-D2 | Primary keys, foreign keys, indexes | P1 | VERIFIED | src/utils/database.py | test_transactions_fk_to_users, test_indexes_created | — | 2026-12-02 |
| P1-D3 | Parameterized SQL throughout | P1 | VERIFIED | src/utils/database.py, pipeline.py | Code review — all DML uses ? placeholders | — | 2026-12-02 |
| P1-D4 | Source-aware deduplication fingerprints | P1 | VERIFIED | src/cleaning/deduplicator.py | test_fingerprint_deterministic, test_fingerprint_different_* | — | 2026-12-02 |
| P1-D5 | Database auto-initialization | P1 | VERIFIED | src/utils/database.py | test_idempotent_initialization | — | 2026-12-02 |
| P1-E1 | Financial overview (income, expenses, net cashflow, etc.) | P1 | VERIFIED | src/analytics/financial.py | test_total_income, test_total_expenses, test_net_savings, test_cash_flow_summary | — | Phase 2 |
| P1-E2 | Category totals and percentages | P1 | VERIFIED | src/analytics/financial.py | test_category_spending_groceries, test_category_spending_percentages_sum_to_100 | — | Phase 2 |
| P1-E3 | Top merchants | P1 | VERIFIED | src/analytics/financial.py | test_top_merchants | — | Phase 2 |
| P1-E4 | Payment method distribution | P1 | VERIFIED | src/analytics/financial.py | test_payment_method_distribution | — | Phase 2 |
| P1-E5 | Daily/weekly/monthly spending patterns | P1 | VERIFIED | src/analytics/financial.py | test_monthly_summary_* | — | Phase 2 |
| P1-E6 | Month-over-month comparison | P1 | VERIFIED | src/analytics/financial.py | test_monthly_summary_oct_income, test_monthly_summary_nov_expenses | — | Phase 2 |
| P1-F1 | Recurring payment detection | P1 | VERIFIED | src/detection/recurring.py | test_netflix_detected_as_monthly, test_irregular_grocery_not_flagged | — | Phase 2 |
| P1-F2 | Display recurring: merchant, amount, frequency, last date | P1 | VERIFIED | src/detection/recurring.py | DB: 43 recurring groups (13/13/17 across 3 users) | — | Phase 3 |
| P1-G1 | Anomaly detection (IQR and/or Z-score) | P1 | VERIFIED | src/detection/anomaly.py | test_outlier_flagged_by_iqr, test_iqr_manual_calculation, test_zscore_manual_calculation | — | Phase 2 |
| P1-G2 | Handle small samples, zero variance, missing values | P1 | VERIFIED | src/detection/anomaly.py | test_zero_variance_no_anomalies, test_too_few_transactions_no_anomalies, test_empty_array | — | Phase 3 |
| P1-G3 | Display anomaly: date, merchant, amount, reason, method | P1 | VERIFIED | src/detection/anomaly.py | DB: 19/205/19 anomalies per user with full metadata | — | Phase 3 |
| P1-H1 | Multi-user analytics with pseudonymous user IDs | P1 | VERIFIED | src/analytics/multiuser.py | test_per_user_summary_user_a, test_all_users_overview | — | Phase 2 |
| P1-H2 | Per-user data isolation | P1 | VERIFIED | all modules | test_user_data_isolation_in_analytics, test_anomaly_isolation, test_per_user_transaction_isolation | — | Phase 3 |
| P1-H3 | Aggregate views without exposing personal records | P1 | VERIFIED | src/analytics/multiuser.py | test_aggregate_category_spending_no_individual_data | — | Phase 2 |
| P1-I1 | ARTHALENS Streamlit dashboard — Executive Overview | P1 | VERIFIED | pages/1_Executive_Overview.py | App HTTP 200; KPIs, bar chart, pie, recent txns, anomaly alerts all render from live DB | — | Phase 4 |
| P1-I2 | Personal Analytics page | P1 | VERIFIED | pages/2_Personal_Analytics.py | Monthly trends, category pie+table, top merchants, MoM, payment methods — all from live DB | — | Phase 4 |
| P1-I3 | Transaction Explorer with search/filter | P1 | VERIFIED | pages/3_Transaction_Explorer.py | Search, date/category/merchant/payment/type filters, table, CSV export, manual correction form | — | Phase 4 |
| P1-I4 | Recurring Payments page | P1 | VERIFIED | pages/4_Recurring_Payments.py | Table with merchant/amount/frequency/last date/estimated next; detection notes; re-detect button | — | Phase 4 |
| P1-I5 | Anomaly Insights page | P1 | VERIFIED | pages/5_Anomaly_Insights.py | Priority KPIs, filters, flagged table, detail view, acknowledge button, histogram | — | Phase 4 |
| P1-I6 | Multi-User Insights page | P1 | VERIFIED | pages/6_MultiUser_Insights.py | Per-user summaries, income/expense comparison, aggregate monthly trend, category comparison | — | Phase 4 |
| P1-I7 | Data Management page (upload, mapping, history) | P1 | VERIFIED | pages/7_Data_Management.py | CSV/XLSX upload with preview+validation+import, sample loader, history, delete with confirmation | — | Phase 4 |
| P1-I8 | ArthaLens identity: navy sidebar, neutral surfaces, teal accents | P1 | VERIFIED | .streamlit/config.toml, assets/style.css, src/utils/ui_helpers.py | Light Streamlit theme, responsive page styling, shared Plotly palette, live browser checks | — | 2026-12-04 |
| P1-I9 | Empty states, loading states, error handling in UI | P1 | VERIFIED | all pages/ | empty_state() helper used on all pages; try/except blocks with st.error; spinner on uploads | — | Phase 4 |
| P1-J1 | File type validation on upload | P1 | VERIFIED | src/ingestion/loader.py | test_unsupported_extension_raises | — | Phase 1 |
| P1-J2 | File size limits (50 MB) | P1 | VERIFIED | src/ingestion/loader.py | MAX_FILE_SIZE_BYTES = 50 MB enforced; FileSizeError raised | — | Phase 1 |
| P1-J3 | .gitignore excludes DB, uploads, processed data | P1 | VERIFIED | .gitignore | .gitignore contains database/, data/processed/, data/raw/ | — | Phase 1 |

## P2 — OPTIONAL REQUIREMENTS

| ID | Description | Priority | Status | Notes |
|----|-------------|----------|--------|-------|
| P2-A | Category budgets and utilization | P2 | DEFERRED | Post-Phase 5 |
| P2-B | CSV exports from Transaction Explorer | P2 | VERIFIED | Implemented in P1-I3 as part of Transaction Explorer | — | Phase 4 |
| P2-C | K-Means customer segmentation | P2 | DEFERRED | Post-Phase 5 |
| P2-D | Basic spending forecasting | P2 | DEFERRED | Post-Phase 5 |

---

## Status Key
- NOT STARTED — work has not begun
- IN PROGRESS — actively being developed
- IMPLEMENTED — code written, not tested
- TESTED — automated test written and run
- VERIFIED — test passed and manually confirmed
- BLOCKED — cannot proceed, reason documented
- DEFERRED — intentionally postponed
