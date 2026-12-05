# ARTHALENS v1.1.1 — College Presentation Guide (8–12 Minutes)

**Target Duration:** ~10 minutes  
**Default Profile:** `user_003` (12 months of synthetic data, Oct 2025 – Sep 2026, 2,393 transactions)  
**Demo Database:** A unique disposable database under the current user's `%TEMP%` directory, created by the setup instructions below.

---

## Pre-Demo Checklist (30 seconds before presenting)

1. From the project root, follow the Windows PowerShell preparation and startup steps in [college_demo_execution_report.md](./college_demo_execution_report.md). They create a fresh database and launch the app on port `8506`.
2. Open **http://localhost:8506** in Chrome.
3. Confirm the sidebar **Active Profile** dropdown is set to **`user_003`**.

---

## Step-by-Step Presentation Sequence

### 1. Introduction to ARTHALENS (~1 min)
- **Page:** Starting screen (`Executive Overview` + sidebar).
- **What to point at:** The ARTHALENS sidebar brand, the 7-page navigation menu, and the synthetic data notice.
- **What it does:** Explains the core problem — raw bank/UPI CSV or Excel exports contain noisy strings like `PHONEPE*SWIGGY` or `UPI/621427/MCDONALDS/oksbi` that are tedious to classify by hand.
- **What to say:**  
  *"ARTHALENS is a local financial transaction analytics platform built with Python, Streamlit, Pandas, Plotly, and SQLite. It takes raw bank and UPI statements, cleans and normalizes merchant names, classifies transactions into 18 categories, prevents duplicate imports, detects recurring bills and unusual spending, and visualizes everything in an interactive 7-page dashboard. All data shown today is synthetic demo data running locally with no external cloud calls."*

---

### 2. Executive Overview (~1 min)
- **Page:** **📊 Executive Overview** (already open).
- **What to observe:**
  - 5 KPI cards: Total Income (**₹35.64L**), Total Expenses (**₹29.19L**), Net Savings (**₹6.45L**), Savings Rate (**18.1%**), Transactions (**2,393**).
  - **Monthly Income vs Expenses** grouped bar chart and **Spending by Category** donut chart.
  - Scroll briefly past **Top 10 Merchants**, **Payment Method Distribution**, **Recent Transactions**, **Anomaly Alerts**, and **Recurring Payments Summary**.
- **What to say:**  
  *"Every number here is computed directly from SQLite. Notice that person-to-person transfers are separated from expenses so moving money between accounts doesn't inflate spending. For this 12-month profile, income is steady at ₹35.64 lakh, expenses are ₹29.19 lakh, giving an 18.1% savings rate."*

---

### 3. Personal Analytics (~1 min)
- **Navigation:** Click **👤 Personal Analytics** in the sidebar.
- **What to observe:** Date range info banner (`2025-10-01` to `2026-09-30` + excluded transfers total), **Monthly Net Savings** bar chart, **Spending by Category** table with % share, **Payment Method Distribution**, **Month-over-Month Expense Change** line chart, and **Income Breakdown**.
- **What to say:**  
  *"Personal Analytics drills deeper into cashflow trends over time—showing which months had higher expenses, month-over-month percentage swings, and which payment channels like UPI or NEFT dominate."*

---

### 4. Transaction Explorer & Show/Hide Columns (~1 min)
- **Navigation:** Click **🔍 Transaction Explorer** in the sidebar.
- **What to click:**
  1. Hover over the **Transactions** table and click the **Show/hide columns** (eye) icon on the top-right table toolbar; uncheck **Method** to show it hiding, then check it back on.
  2. Scroll to **Manual Category Correction** at the bottom (optional quick look or apply to 1 row).
- **What to say:**  
  *"Here we can inspect individual transactions, customize visible columns on the fly, and even override a category manually. Manual corrections set `is_manual_override = 1` and record an audit trail so future rule re-runs never overwrite user choices."*

---

### 5. Filtering & Search (~1 min)
- **Page:** **🔍 Transaction Explorer** (stay on Page 3).
- **What to click:** In the **🔎 Filters** expander at the top, type **`Swiggy`** into **Merchant** and press **Enter** (optionally set **Type** to `debit`).
- **What the audience observes:** Metrics immediately update to **Results: 137**, **Total Debits: ₹76,122**, and the table shows only Swiggy orders (`PHONEPE*SWIGGY`, `BHIM*SWIGGYBLR`, `UPI/…/SWIGGY/…`).
- **What to say:**  
  *"Even though the raw bank descriptions arrived in different UPI and gateway formats like `BHIM*SWIGGYBLR` and `UPI/522540/SWIGGY/oksbi`, our regex merchant normalizer unified them all under `Swiggy`."*

---

### 6. CSV Browser Download (~45 sec)
- **Page:** **🔍 Transaction Explorer** (still filtered to `Swiggy`).
- **What to click:** Click **⬇️ Download filtered transactions as CSV**.
- **What the audience observes:** Chrome downloads `arthalens_user_003_transactions.csv` containing the exact filtered rows and clean column headers.
- **What to say:**  
  *"Whatever filter view the user has active can be exported straight from the browser as a UTF-8 CSV file for Excel or external reporting."*
- *(Clear the `Swiggy` filter before moving on, or leave it—it doesn't affect other pages.)*

---

### 7. Recurring Payments (~1 min)
- **Navigation:** Click **🔁 Recurring Payments** in the sidebar.
- **What to observe:** **17** recurring groups, **₹13,978** est. monthly commitment, **₹4,803** est. weekly × 4, table with **Next Expected (est.)** column, bar chart, and **View detection notes for each merchant** expander.
- **What to click:** Expand **View detection notes for each merchant** to show the statistical explanation.
- **What to say:**  
  *"Recurring detection uses a two-tier algorithm: monthly-bucket consistency across at least 3 months (CV ≤ 0.3) for subscriptions like Netflix, Rent, Gym, and BESCOM, plus a 7–10 day weekly interval check. Notice the 'Next Expected' dates are explicitly marked `(est.)` because they are historical projections, not confirmed bank schedules."*

---

### 8. Anomaly Insights (~1 min)
- **Navigation:** Click **⚠️ Anomaly Insights** in the sidebar.
- **What to observe:** Priority breakdown KPIs, **Priority** / **Detection Method** / **Category** filters, and **Transaction Detail** showing exact statistical evidence.
- **What to click:** Filter **Priority** to `high`, then inspect the **Statistical Evidence** line under **Transaction Detail**.
- **What to say:**  
  *"We flag unusual expenses—not fraud—for user review using two statistical methods: per-category/global IQR fences and per-category Z-score (≥ 3.0σ). Recurring subscriptions are excluded from the global IQR pool so expected rent or SIP payments don't create false alarms. Users can review the exact threshold evidence and click Acknowledge to mark an item reviewed."*

---

### 9. Multi-User Insights (~1 min)
- **Navigation:** Click **👥 Multi-User Insights** in the sidebar.
- **What to observe:** **User Financial Summaries** table (`User A`, `User B`, `User C` — pseudonymous labels, no raw descriptions leaked in aggregate views), **Income vs Expenses Comparison**, **Aggregate Monthly Spending**, and **Category Spending Comparison by User**.
- **What to click:** Switch **Active Profile** in the sidebar from **`user_003`** to **`user_001`**, pointing out that the sidebar profile scopes personal pages while aggregate views remain anonymized.
- **What to say:**  
  *"ArthaLens supports multiple profiles with strict `WHERE user_id = ?` query isolation. Multi-User Insights compares anonymized totals and category distributions without exposing raw personal transaction descriptions."*

---

### 10. Data Management, Sample File Import, Validation & History (~2 min)
- **Navigation:** Click **📁 Data Management** in the sidebar (ensure Active Profile is `user_001`).
- **What to click (in sequence):**
  1. On **⬆️ Upload File**, click **Browse files** and select `data/sample/bank_c_user_001.csv`.
  2. Point out automatic format detection (`detected format: bank_c`), expand **🗺️ Column Mapping** briefly, and show **Valid rows: 10** / **Invalid rows: 2** (expand **⚠️ Validation issues** to show why the 2 footer/summary lines were rejected cleanly).
  3. Click **✅ Import Transactions** → observe `✅ Import complete! Inserted: 10 · Duplicates: 0 · Invalid: 2`.
  4. *(Optional duplicate demo)* Click **✅ Import Transactions** a second time or mention SHA-256 deduplication prevents double-counting.
  5. Click the **📋 Import History** tab → point out the new `batch_id` row (`bank_c`, `total_rows=12`, `valid_rows=10`, `invalid_rows=2`) and the **Database Information** table.
- **What to say:**  
  *"Data Management handles Bank A, Bank B, Bank C, generic CSV, and Excel files up to 50 MB. Here it automatically skipped Bank C's multi-row header metadata, validated all rows, rejected the 2 non-transaction summary lines instead of crashing, inserted the 10 valid rows, ran categorization and detection, and logged the batch in Import History. Every row gets a SHA-256 fingerprint so re-uploading the same file inserts zero duplicates."*

---

### 11. Honest Closing & Limitations (~45 sec)
- **What to disclose openly to evaluators:**
  1. **No real authentication:** Profile switching is simulated for demonstration; production use with real bank data requires HTTP auth and per-session authorization.
  2. **INR & CSV/XLSX only:** Multi-currency conversion and PDF statement parsing are not implemented.
  3. **Local SQLite scope:** Designed for single-node local usage (WAL mode + `busy_timeout=5000`), not multi-tenant cloud concurrency.
  4. **Rule-based + statistical methods:** Categorization uses deterministic regex rules and anomaly detection uses IQR/Z-score (requires ≥ 3 transactions per category).
