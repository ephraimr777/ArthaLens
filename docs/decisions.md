# ARTHALENS Technical Decisions

Last updated: 2026-12-02 (Phase 0)

---

## DEC-001: Dataset Selection
**Date:** 2026-12-02  
**Decision:** Use `synthetic_12_month_statement.csv` from `abhiminav/personal-finance-intelligence` (GitHub) as the primary demonstration dataset, supplemented by `bank_a_user_001.csv` and `bank_b_user_001.csv` from the same repo for multi-user testing. Also use `bank_c_user_001.csv` as a "complex format" test case.

**Reason:**
- 2,393 rows, 12 months (2025-10-01 to 2026-09-30), Indian context, INR currency
- Labelled synthetic — can be distributed without privacy concern
- Multiple column format variants (bank_a vs bank_b vs bank_c) provide realistic column-mapping tests
- Multiple users (bank_a, bank_b) support multi-user analytics
- Rich merchant variety: Swiggy, Zomato, Netflix, Spotify, Groww, BESCOM electricity, rent, salary, UPI transfers

**Rejected alternatives:**
- `PRATIK-018/upi-transaction-forensics`: 250,000 rows with no individual user_id — only aggregate demographic categories. Does not support per-user personal analytics. The dataset is Kaggle-sourced with an unclear license. Would require major architectural adaptation for no P1 benefit.
- Mendeley dataset (data.mendeley.com/datasets/dnxtg6n4rv/1): Could not confirm access — URL returned HTTP errors during automated checks. Not investigated further.

---

## DEC-002: Currency Handling
**Date:** 2026-12-02  
**Decision:** All sample datasets are INR-only. The ingestion module will preserve the currency field. Analytics will refuse to mix currencies and will display a warning if mixed-currency records are detected in a single user's account. No currency conversion will be implemented.

**Reason:** Prevents silent financial calculation errors. INR is the only currency present in selected datasets.

---

## DEC-003: Synthetic User Strategy
**Date:** 2026-12-02  
**Decision:** Three pseudo-users will be created:
- `user_001` — `bank_a_user_001.csv` (Bank A format: Date, Description, Debit, Credit, Balance)
- `user_002` — `bank_b_user_001.csv` (Bank B format: Txn Date, Value Date, Narration, Withdrawal Amt, Deposit Amt, Closing Balance)
- `user_003` — `synthetic_12_month_statement.csv` (12-month history, same format as bank_a — the primary analytics user)

All three are clearly labelled SYNTHETIC in the UI and documentation. No real user data is used.

**Reason:** Enables multi-user analytics and demonstrates the column-mapping flexibility without requiring real personal data.

---

## DEC-004: Deduplication Strategy
**Date:** 2026-12-02  
**Decision:** Use a source-aware fingerprint: SHA-256 hash of `user_id + source_file_name + transaction_date + description_raw + amount`. This fingerprint is stored in the transactions table as `source_fingerprint` with a UNIQUE constraint.

**Reason:** Transaction descriptions alone are not unique identifiers (same merchant, same amount on different dates should not be deduplicated). Combining user, source, date, description and amount provides reliable identity without requiring a bank-issued reference number (which is absent in many CSV formats).

---

## DEC-005: Internal Transfer Handling
**Date:** 2026-12-02  
**Decision:** Transactions matching patterns like `IMPS/P2A/`, `NEFT/`, `UPI/[name]/` to known personal counterparties will be categorized as `Transfers`. They will be excluded from both income and expense totals in the financial overview. Net cash flow will be calculated as `(Income excl. transfers) - (Expenses excl. transfers)`.

**Reason:** Double-counting internal transfers as either income or expense would corrupt cash-flow calculations.

---

## DEC-006: Anomaly Detection Approach
**Date:** 2026-12-02  
**Decision:** Use IQR method as primary, Z-score as secondary. Apply per-category grouping when a category has ≥ 10 transactions. Fall back to global IQR when insufficient per-category data exists. Flag transactions where amount > Q3 + 1.5*IQR (IQR) or |Z| > 3 (Z-score).

**Reason:** IQR is robust to non-normal distributions and extreme outliers. Z-score is familiar and interpretable. Both methods annotated in results so users understand the basis.

---

## DEC-007: Recurring Payment Detection Approach
**Date:** 2026-12-02  
**Decision:** Group by normalized merchant name. Within each merchant group, check for ≥ 3 occurrences. Compute median interval between transactions. Flag as recurring if: (a) ≥ 3 occurrences AND (b) coefficient of variation of intervals ≤ 0.5 AND (c) median interval is between 7 and 35 days (weekly or monthly pattern).

**Reason:** More than 2 occurrences + low interval variance = strong recurring signal. The 7–35 day window captures weekly subscriptions (7 days) and monthly bills (28–32 days). CV ≤ 0.5 allows for minor scheduling variation without false positives from coincidental repeats.

---

## DEC-008: Tech Stack
**Date:** 2026-12-02  
**Decision:** Python 3.9.6 (system), Pandas 2.3.3, NumPy 1.26.4, SciPy 1.13.1, SQLite (stdlib), Streamlit (to install), Plotly (to install), openpyxl (to install), Pytest 8.4.2.

**Reason:** These are the specified technologies. All available locally (or installable via pip). No React, FastAPI, PostgreSQL, or cloud dependencies.

---

## DEC-009: Module Structure
**Date:** 2026-12-02  
**Decision:**
```
src/
  ingestion/    — file reading, column mapping, validation
  cleaning/     — normalization, deduplication
  categorization/ — merchant rules, category assignment
  analytics/    — financial calculations, summaries
  detection/    — recurring, anomaly
  reporting/    — export utilities
  utils/        — database, schema, helpers
pages/          — Streamlit multi-page UI
config/         — categories.json, merchant_rules.json
```

**Reason:** Clean separation of business logic from UI. Analytics modules are testable independently of Streamlit.

## DEC-010: Categorizer Rule Priority (Phase 2)
**Date:** Phase 2  
**Decision:** Rules table runs BEFORE the P2P heuristic. Specific merchant patterns (OLA, UBER, MCDONALDS) will override the generic UPI P2P pattern.

**Reason:** Prevents merchant payments via UPI (which match the P2P regex) from being incorrectly labelled as Transfers.

---

## DEC-011: Recurring Detection Uses Monthly Buckets (Phase 2)
**Date:** Phase 2  
**Decision:** Monthly recurring detection buckets transactions by `YYYY-MM`. A merchant with ≥ 3 consecutive monthly appearances and coefficient of variation (CV) of monthly median amounts ≤ 0.3 is flagged monthly-recurring.

**Reason:** More reliable than raw interval analysis for monthly subscriptions with varying day-of-month execution.

---

## DEC-012: Z-score threshold uses `>=` not `>` (Phase 2)
**Date:** Phase 2  
**Decision:** Z-score flagging condition is `z >= Z_THRESHOLD` (3.0), not `z > 3.0`.

**Reason:** Consistency with the stated "flag when Z exceeds 3" requirement. Edge case: a transaction with exactly Z=3.0 is flagged (conservative).

---

## DEC-013: apply_categories_to_db skips rows with existing category_id (Phase 2)
**Date:** Phase 2  
**Decision:** Rows with a non-NULL `category_id` are treated as "already set" and skipped by `apply_categories_to_db`. This preserves manual corrections.

**Reason:** Manual overrides must survive automated re-categorization runs.

---

## DEC-014: Global IQR excludes is_recurring=1 transactions (Phase 3)
**Date:** Phase 3  
**Decision:** The global IQR pass in `detect_anomalies()` excludes transactions with `is_recurring=1`. Per-category IQR still runs on all transactions including recurring ones.

**Reason:** Large-but-regular recurring payments (rent ₹31,500, SIP ₹8,500) were systematically inflating the global IQR count. A recurring payment that is an outlier *within its own category* is still worth flagging (e.g., unusually large electricity bill), but it should not drive up the global anomaly rate.

---

## DEC-015: VI telecom pattern uses word boundary (Phase 3)
**Date:** Phase 3  
**Decision:** The `VI` (Vodafone Idea) pattern in utility rules is now `\bVI\b` with word boundaries.

**Reason:** Without boundaries, `VI` matched inside `VIKAS JAIN` — a P2P transfer description — incorrectly assigning it to Utilities instead of Transfers.

---

## DEC-016: Gateway-prefix merchant rules added (Phase 3)
**Date:** Phase 3  
**Decision:** Added 19 rules for `PAYTM*`, `PHONEPE*`, `GPAY*`, `BHIM*`, `BHARATPE*` prefix patterns before the generic INTERNET/BROADBAND rules.

**Reason:** 85 transactions in the dataset used gateway-prefixed merchant descriptions (e.g., `GPAY*MCDONALDS`, `BHIM*OLABLR`) that were falling through to "Other".

---

## DEC-017: UPI slash-format merchant rules (Phase 3)
**Date:** Phase 3  
**Decision:** Added rules for `UPI/\d+/MERCHANT/bank` format (e.g., `UPI/621427/MCDONALDS/oksbi`).

**Reason:** These are merchant payments, not P2P transfers, but the existing `_P2P_RE` regex matched the `UPI/\d+/[A-Z ]{3,}/` pattern. Known-merchant check in `_is_p2p()` was required but `MCDONALDS` with the slash format was not in `_KNOWN_MERCHANTS_RE` range. Explicit UPI-slash rules in `_CATEGORY_RULES` run before the P2P heuristic.

---


---

## DEC-018: Dashboard Architecture — Multi-Page Streamlit
**Date:** Phase 4  
**Decision:** Use Streamlit's native multi-page architecture (pages/ directory with numbered files). `app.py` is the home/entry point. Each page is a self-contained module that opens its own DB connection via `initialize_database()`.

**Reason:** Clean separation of pages. Streamlit's native multi-page routing avoids manual session-state page management. Number-prefix on filenames controls sidebar order.

---

## DEC-019: Shared DB Connection Strategy
**Date:** Phase 4  
**Decision:** Each page calls `initialize_database(DB_PATH)` individually. No global singleton passed between pages. `@st.cache_resource` used in `app.py` for the home page connection; individual pages open their own connections.

**Reason:** Streamlit pages run as separate script contexts. Passing a connection across pages via session_state is fragile on some Streamlit versions. Opening a fresh connection per page is safe with SQLite WAL mode.

---

## DEC-020: Dashboard User Selector — Sidebar Global
**Date:** Phase 4  
**Decision:** A user selector in `app.py`'s sidebar sets `st.session_state["selected_user"]`. All personal analytics pages read this value. The Multi-User Insights page always shows all users regardless of selector.

**Reason:** Provides a single point for user switching visible across all pages. Session state persists within a browser tab session.

---

## DEC-021: Next Payment Estimate Labelling
**Date:** Phase 4  
**Decision:** The Recurring Payments page computes `last_date + median_interval_days` as the "estimated next payment" and always displays it with an `[Estimate]` badge and an explanatory note. It is never presented as a confirmed scheduled payment.

**Reason:** We have no access to future billing schedules. The estimate is a statistical projection. Users must not rely on it for financial planning without verification.

---

## DEC-022: Anomaly Acknowledgement
**Date:** Phase 4  
**Decision:** The Anomaly Insights page includes an "Acknowledge" button that sets `is_anomaly = 0` on the transactions table for the selected transaction. This removes it from future anomaly result views but does NOT delete the anomaly_results record.

**Reason:** Preserves audit trail in anomaly_results while giving users a way to dismiss false positives. The anomaly_results table retains the full detection history.

---

## DEC-023: CSV Export in Transaction Explorer
**Date:** Phase 4  
**Decision:** Filtered transactions can be exported as CSV via `st.download_button`. The export uses the current filtered DataFrame and excludes `transaction_id`, `source_fingerprint`, and internal DB fields. It includes: date, description, amount, type, category, merchant, payment method.

**Reason:** Gives users a portable copy of their filtered data. Internal DB fields (fingerprints, IDs) are not useful to end users and should not be exported.



---

## DEC-024: BUG-001 Fix — Add is_manual_override to DDL + migration
**Date:** Stage 1 (December 2026)  
**Decision:** Add `is_manual_override INTEGER NOT NULL DEFAULT 0` to `_DDL_TRANSACTIONS` DDL string in `database.py`. Add a migration block in `initialize_database()` that runs `PRAGMA table_info` and issues `ALTER TABLE ... ADD COLUMN` only if the column is absent.

**Reason:** Column was previously added only via ALTER TABLE in `manual_correction.py`, which is only called by Page 3. Fresh deployments crashed on any query referencing the column before Page 3 was visited. The migration block preserves backward compatibility with existing databases.

---

## DEC-025: BUG-002 Audit — FK enforcement is application-correct
**Date:** Stage 1 (December 2026)  
**Decision:** No code change required. All DB connections go through `get_connection()` which sets `PRAGMA foreign_keys = ON`. Add docstring warning that raw `sqlite3.connect()` must never be used outside `get_connection()`.

**Reason:** Full audit of all pages and modules confirmed zero raw connection calls. BUG-002 was a documentation classification issue, not a code bug.

---

## DEC-026: BUG-003 Fix — Atomic deletion including category_corrections
**Date:** Stage 1 (December 2026)  
**Decision:** Add `DELETE FROM category_corrections WHERE user_id=?` before `DELETE FROM transactions` in Page 7's deletion flow. Wrap all four DELETEs in a single `with conn:` block.

**Reason:** FK constraint on `category_corrections(transaction_id)` → `transactions(transaction_id)` causes IntegrityError when transactions are deleted with existing corrections. Atomic `with conn:` block ensures either all or none of the records are deleted.

---

## DEC-027: BUG-004 Fix — Recurring flag scoped to subscription-tier transactions only
**Date:** Stage 1 (December 2026)  
**Decision:** For each recurring merchant, set `is_recurring=1` only on the minimum-amount transaction per calendar month (the subscription-charge proxy), not on all transactions from that merchant.

**Reason:** Merchants like Domino's are detected as recurring (appear every month) but generate 2–3 variable-amount orders per month. Flagging all orders as `is_recurring=1` excluded large individual orders from anomaly detection. The minimum-amount transaction is the best proxy for the expected subscription charge (consistent with `median_amount`). Pure subscription merchants (1 txn/month) are unaffected — their only transaction per month is both the minimum and the subscription charge.

---

## DEC-028: BUG-005 Fix — apply_categories_to_db respects is_manual_override
**Date:** Stage 1 (December 2026)  
**Decision:** Change the skip condition in `apply_categories_to_db()` from `category_id IS NOT NULL` to `is_manual_override = 1`.

**Reason:** The original condition skipped all pre-categorized rows regardless of whether they were manually set. This prevented rule updates from propagating to existing auto-assigned transactions. The correct behavior: only user-set corrections (is_manual_override=1) are immutable; all auto-assigned rows should be re-evaluated when rules change.
