# ARTHALENS — Known Issues

**Last Updated:** v1.1.1 Final Verification (December 2026)

---

## ACTIVE ISSUES

### KI-001 — user_003 anomaly rate 8.8% (acceptable, documented)
**Severity:** Low  
**Phase discovered:** Phase 3  
**Status:** Accepted — not a bug

**Description:** user_003 has 205 anomalies / 2,333 debit transactions = 8.8% anomaly rate. Some of these are legitimate anomalous months for recurring merchants (e.g., electricity bill spikes by season, unusually large grocery orders).

**Analysis:** Per-category IQR correctly flags month-to-month spikes within a merchant category. These are real "unusual" transactions and appropriate to surface to the user. Recurring payments excluded from global IQR (DEC-014) already reduced the original 275 anomalies to 205.

**Mitigation:** Anomaly page labels these as "transactions requiring review" not proof of fraud. Review priority (high/medium/low) helps user triage.

---

### KI-002 — user_001 and user_002 have identical transactions
**Severity:** Low / Expected  
**Phase discovered:** Phase 1  
**Status:** Documented — by dataset design

**Description:** bank_a_user_001.csv and bank_b_user_001.csv contain the same underlying transactions but with different column names (by dataset design). The deduplication correctly treats them as different users (different user_id in fingerprint), so both are stored.

**Mitigation:** This is expected for the synthetic demonstration dataset. Real user data would not have this overlap.

---

### KI-003 — ~~Merchant normalizer does not cover all gateway variants~~ **RESOLVED in Phase 4**
**Severity:** Low
**Phase discovered:** Phase 3
**Status:** ✅ RESOLVED — Phase 4

**Fix applied:** `merchant_normalizer.py` updated with:
- 26 gateway-prefix rules: `PAYTM*`, `GPAY*`, `BHIM*`, `PHONEPE*`, `BHARATPE*` with city-suffix `\w*` (handles `BHIM*SWIGGYBLR`, `GPAY*MCDONALDSBLR`, etc.)
- 16 UPI-slash-merchant rules: `UPI/\d+/CROMA/bank` → Croma
- 14 UPI-dash-merchant rules: `UPI-OLA-ref`, `UPI-SWIGGY-ref`
- MCDONALDS\*ORDER, AMAZON\*ORDER, UBER\*ORDER patterns
- INTERNET/BROADBAND, MOBILE RECHARGE standalone patterns
- Expanded `_KNOWN_MERCHANT_KEYWORDS` set (40+ merchants) to prevent P2P false-classification
- **Result:** 89.6% merchant name coverage (346 NULL = only Transfers/P2P — correct)

---

### KI-004 — IMPS/P2A person transfers still appear in anomaly list
**Severity:** Low
**Phase discovered:** Phase 3
**Status:** ✅ CONFIRMED CORRECT — Stage 1 audit verified

**Description:** Verified in Stage 1 audit: the Transfers category has `category_type='transfer'` in the seed table, and all anomaly queries filter on `category_type IN ('expense', 'other')`. IMPS/P2A transfers are correctly excluded from anomaly detection. The original concern is resolved — no action needed.

---

### KI-005 — 7 of 18 categories have zero transactions in synthetic dataset
**Severity:** Low / Documentation
**Phase discovered:** Stage 1 Audit
**Status:** Accepted — documented

**Description:** The following 7 categories exist in the DB schema and have working categorization rules, but no transactions in the synthetic demo dataset exercise them: Healthcare, Education, Entertainment, Travel, Refunds, Cash Withdrawals, Other.

**Analysis:** The synthetic dataset (`synthetic_12_month_statement.csv`) represents a typical young urban professional's expenses and does not include medical, educational, travel, or cash-withdrawal transactions. The categorizer rules are correct and would categorize real transactions accurately.

**Mitigation:** Documentation updated to state "11 of 18 categories exercised by demo data."

---

### KI-006 — No `ON DELETE CASCADE` on FK relationships
**Severity:** Medium
**Phase discovered:** Stage 1 Audit
**Status:** Mitigated — open for future schema migration

**Description:** `anomaly_results` and `category_corrections` reference `transactions(transaction_id)` via FK without `ON DELETE CASCADE`. With FK enforcement on, deletion order matters. The Data Management page was fixed (BUG-003) to delete child tables first. However, adding `ON DELETE CASCADE` to the DDL is cleaner and would eliminate reliance on correct delete ordering.

**Workaround:** Page 7 deletion flow deletes all child tables before `transactions` in a single atomic transaction (fixed in BUG-003).

**To fix properly:** Requires a schema migration (rename-create-copy-drop pattern for `anomaly_results` and `category_corrections`).

---

### KI-007 — ~~No dashboard page import tests~~ **RESOLVED in Stabilization / Final QA**
**Severity:** Medium
**Phase discovered:** Stage 1 Audit
**Status:** ✅ RESOLVED

**Resolution:** `TestBug007DashboardPageImports` in `tests/test_stabilization.py` verifies syntax and module imports across `app.py` and all 7 pages, plus full live Chromium verification of all 7 pages and 53 UI control groups. See `docs/final_verification_report.md` and `docs/remaining_issues.md`.

---

## RESOLVED ISSUES

### KI-R09 — BUG-014..017: Final Verification & Browser QA Fixes (RESOLVED v1.1.1)
- **BUG-014:** Added `get_db_path()` (`ARTHALENS_DB_PATH` env override) across `src/utils/database.py`, `app.py`, and `pages/1..7.py` so testing and demonstrations run safely on disposable DBs.
- **BUG-015:** Fixed Plotly charts rendering `"undefined"` when `title=""` by passing `dict(text="")` instead of `None` in `src/utils/ui_helpers.py`.
- **BUG-016 (historical):** Fixed `st.metric` contrast in the original dark theme. The current ArthaLens design uses a light theme.
- **BUG-017:** Fixed Excel uploads logging `source_type="csv"` in `pages/7_Data_Management.py` (`source_type="xlsx"` for `.xlsx`/`.xls`).
- **Result:** 12 new regression tests in `TestFinalVerificationFixes`; full suite **333/333 passing**.

### KI-R04 — BUG-001: `is_manual_override` missing from DDL (RESOLVED Stage 1)
**Phase:** Stage 1 bugfix
**Root cause:** Column added via ALTER TABLE in `manual_correction.py` only; not in canonical `_DDL_TRANSACTIONS`.
**Fix:** Column added to DDL + migration block in `initialize_database()`.
**Result:** Fresh DB has column immediately; existing DB migrated automatically.

### KI-R05 — BUG-003: Data deletion missing `category_corrections` cleanup (RESOLVED Stage 1)
**Phase:** Stage 1 bugfix
**Root cause:** `category_corrections` DELETE omitted from deletion flow in Page 7.
**Fix:** Added `DELETE FROM category_corrections` before `DELETE FROM transactions`; wrapped in single atomic `with conn:` block.

### KI-R06 — BUG-004: Recurring detection over-flagged all merchant transactions (RESOLVED Stage 1)
**Phase:** Stage 1 bugfix
**Root cause:** `is_recurring=1` set on ALL transactions from recurring merchants, not just subscription-tier ones.
**Fix:** Per-merchant loop selects minimum-amount transaction per month as subscription proxy; only those receive `is_recurring=1`.
**Result:** Large variable orders (e.g., ₹800 Domino's) now detectable by anomaly detection.

### KI-R07 — BUG-005: `apply_categories_to_db` skipped all pre-categorized rows (RESOLVED Stage 1)
**Phase:** Stage 1 bugfix
**Root cause:** Skip condition was `category_id IS NOT NULL` instead of `is_manual_override = 1`.
**Fix:** Condition corrected to `is_manual_override`; auto-assigned rows now re-evaluated when rules change.

### KI-R08 — BUG-009: No server-side file upload size enforcement (RESOLVED Stage 1)
**Phase:** Stage 1 bugfix
**Root cause:** "Max 50 MB" was a UI hint only; no programmatic check existed.
**Fix:** Added `_MAX_UPLOAD_BYTES = 50 * 1024 * 1024` guard and extension whitelist check in Page 7.

### KI-R01 — 325 transactions categorized as "Other" (9.7%)
**Phase:** Phase 3  
**Root causes found and fixed:**
- 88 transactions: `UPI-ref-PERSONNAME` dash format → now correctly → Transfers
- 85 transactions: Gateway-prefixed merchants (`GPAY*MCDONALDS`, `BHIM*OLABLR`) → now → Food & Dining / Transportation
- 27 transactions: INTERNET/BROADBAND descriptions → now → Utilities
- 16 transactions: `MCDONALDS*ORDER######` → now → Food & Dining
- 16 transactions: `VI` word boundary false match in VIKAS JAIN → now → Transfers
**Result:** 0 "Other" transactions (0.0%)

### KI-R02 — 275 anomalies for user_003 (11.5%) with recurring false positives
**Phase:** Phase 3  
**Root cause:** Global IQR included `is_recurring=1` transactions (rent ₹31,500, SIP ₹8,500) in its global expense pool, causing systematic false positives.  
**Fix:** Global IQR excludes `is_recurring=1`; per-category IQR still runs on all.  
**Result:** 205 anomalies (8.8%) — appropriate level.

### KI-R03 — VI regex false match in Utilities
**Phase:** Phase 3  
**Root cause:** `VI` (Vodafone Idea) pattern without word boundaries matched `VIKAS JAIN` inside UPI descriptions.  
**Fix:** Changed to `\bVI\b`.  
**Result:** VIKAS JAIN payments correctly classified as Transfers.
