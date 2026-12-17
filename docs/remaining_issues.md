# ARTHALENS v1.1.1 — Remaining Issues & Limitations

**Audit date:** 2026-12-03  
**Scope:** Local / college project demonstration

---

<<<<<<< HEAD
## Backend audit update — 2026-12-18

The follow-up backend audit added validation for finite positive transaction amounts,
preserved zero balances, rejected ambiguous single-amount debit/credit flags, and
stopped malformed CSV rows from being silently skipped. It also corrected direction-aware
categorization, refreshed stale recurring/anomaly results, and kept real-account analytics
separate from synthetic demo data. The current pytest result is reported with the audit
handoff rather than inferred from the older verification below.

The REST API now has JWT authentication. This does not add authentication to the separate
Streamlit demo, nor does it provide TLS, rate limiting, or database encryption.

---

=======
>>>>>>> origin/main
## 1. Functional Defects

**None.** No unresolved functional defects remain in ingestion, validation, deduplication, categorization, financial analytics, recurring detection, anomaly detection, manual correction, multi-user query isolation, CSV export, or UI controls.

---

## 2. Minor UI / Framework Behavior Notes (Non-Blocking)

1. **Streamlit `st.tabs` resets to Tab 1 on rerun (`pages/7_Data_Management.py`):**
   - Because `st.tabs` in Streamlit 1.45 does not maintain active tab index across full script reruns, changing the user dropdown or clicking an action button inside **Load Sample Data** or **Delete Upload Data** switches the visual tab focus back to **Upload File** while still executing the action and rendering the result message inside the originating tab.
   - **Impact:** Low (cosmetic navigation quirk; all operations execute accurately). Preserved `st.tabs` to avoid altering existing UI structure.

2. **Cached vs. re-detected anomaly count difference (`205` vs `269` for `user_003`):**
   - `database/arthalens.db` holds `205` pre-computed `anomaly_results` rows for `user_003` from before the Stage 1 `BUG-004` recurring-flag scope fix. Re-running `detect_anomalies()` on a freshly initialized DB (or clicking **Re-detect Anomalies**) produces `269` anomalies because non-minimum variable orders from recurring merchants (e.g., Domino's, Zomato) are no longer excluded from the global IQR pool.
   - **Impact:** Expected behavior reflecting the `BUG-004` fix; `database/arthalens.db` was intentionally left unmodified.

3. **Anomaly acknowledgement toast cleared by immediate `st.rerun()` (`pages/5_Anomaly_Insights.py`):**
   - Clicking **Acknowledge — Mark as Reviewed** calls `st.success(...)` followed immediately by `st.rerun()`, so the user sees the row removed and KPI count decrement immediately rather than a persistent toast banner.

---

## 3. Untested Controls

**None.** All 53 distinct application feature/control groups (including `st.dataframe` Show/hide columns, sidebar collapse/expand, and browser CSV file download) passed verification. Nine Streamlit-native toolbar utilities (table search/fullscreen/native grid download) are framework-provided and marked `N/A`.

---

## 4. Security Limitations (Accepted for Local/College-Demo Scope)

<<<<<<< HEAD
1. **Streamlit demo profile selector is not authentication:**
   - The sidebar profile selector (`user_001` / `user_002` / `user_003`) remains a **simulated profile switcher**. The separate FastAPI backend uses JWT bearer authentication and scopes its data routes to the authenticated user.
   - **Production requirement:** Keep the Streamlit demo local or add server-side sessions and authorization before exposing it; deploy the API behind HTTPS and add rate limiting before importing real financial data.
=======
1. **No real HTTP authentication or access control:**
   - The sidebar profile selector (`user_001` / `user_002` / `user_003`) is a **simulated profile switcher**, not authentication. Any user with access to the local browser URL can switch profiles or delete demo data.
   - **Production requirement:** Implement OAuth/session-based authentication and server-side user authorization before hosting or importing real personal financial data.
>>>>>>> origin/main
2. **No TLS/HTTPS or rate limiting:** Runs over plain HTTP on `localhost` (`127.0.0.1`).
3. **No encryption at rest:** SQLite file (`database/arthalens.db`) is unencrypted on local disk.

---

## 5. Deployment & Feature Scope Limitations

1. **Local-only execution:** No cloud deployment URL, Dockerfile, or reverse-proxy configuration is included.
2. **SQLite single-writer concurrency:** Adequate for single-user local demos (`WAL` + `PRAGMA busy_timeout=5000`), not intended for high-concurrency multi-user production servers.
3. **INR currency only:** No multi-currency conversion.
4. **CSV/XLSX only:** PDF bank statements and live bank APIs are not supported.
5. **Demo dataset coverage:** 11 of 18 categories contain rows in the synthetic demo dataset; the remaining 7 categories (Healthcare, Education, Entertainment, Travel, Refunds, Cash Withdrawals, Other) are covered by unit tests and rule engine patterns.
