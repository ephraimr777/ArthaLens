# ArthaLens System Architecture

## 1. Architecture Overview

ArthaLens is a local-first Python financial analytics application built around a modular processing pipeline and a seven-page Streamlit dashboard. All data ingestion, normalization, categorization, statistical detection, and analytics modules live under `src/` with zero Streamlit dependencies, allowing the core engine to be tested independently via `pytest` and consumed cleanly by the UI layer under `pages/`.

```mermaid
flowchart LR
    subgraph Input["Input Sources"]
        CSV["Bank CSV Files<br/>(Bank A / B / C / Generic)"]
        XLSX["Excel Statements<br/>(.xlsx / .xls)"]
        SAMPLE["Synthetic Sample CSVs<br/>(data/sample/)"]
    end

    subgraph Ingestion["Ingestion & Cleaning Layer"]
        LOAD["loader.py<br/>Encoding, delimiter &amp; header scan"]
        MAP["column_mapper.py<br/>Format detection &amp; field mapping"]
        VAL["validator.py<br/>Date, description &amp; amount checks"]
        CLN["cleaner.py &amp; merchant_normalizer.py<br/>185 regex rules, P2P detection"]
        DEDUP["deduplicator.py<br/>SHA-256 source fingerprint"]
    end

    subgraph Categorization["Categorization Layer"]
        CAT["categorizer.py<br/>99 rules · 18 categories"]
        CORR["manual_correction.py<br/>is_manual_override protection"]
    end

    subgraph Storage["Storage Layer"]
        DB[("SQLite<br/>database/arthalens.db<br/>9 tables · WAL · FK=ON")]
    end

    subgraph Analytics["Analytics & Detection Layer"]
        FIN["financial.py<br/>Overview, monthly &amp; category math"]
        REC["recurring.py<br/>Monthly-bucket &amp; weekly tiers"]
        ANOM["anomaly.py<br/>IQR &amp; Z-score outlier flags"]
        MU["multiuser.py<br/>Isolated &amp; aggregate views"]
    end

    subgraph Presentation["Presentation Layer (Streamlit 1.45+)"]
        APP["app.py<br/>st.navigation &amp; profile selector"]
        PAGES["7 Dashboard Pages<br/>Plotly charts · Dataframes · CSV export"]
    end

    CSV --> LOAD
    XLSX --> LOAD
    SAMPLE --> LOAD
    LOAD --> MAP --> VAL --> CLN --> DEDUP --> DB
    DB <--> CAT
    DB <--> CORR
    DB --> FIN
    DB --> REC
    DB --> ANOM
    DB --> MU
    FIN --> PAGES
    REC --> PAGES
    ANOM --> PAGES
    MU --> PAGES
    APP --> PAGES
```

---

## 2. Component Responsibilities

| Layer | Module | Responsibility |
|---|---|---|
| **Entry Point** | `app.py` | Configures page layout, defines `st.navigation()` across 7 pages (`expanded=True`), loads `assets/style.css`, initializes SQLite via `get_db_path()`, and renders the sidebar profile switcher (`selected_user`). |
| **UI Pages** | `pages/1..7_*.py` | Seven focused dashboard views reading live from SQLite (`Executive Overview`, `Personal Analytics`, `Transaction Explorer`, `Recurring Payments`, `Anomaly Insights`, `Multi-User Insights`, `Data Management`). |
| **UI Helpers** | `src/utils/ui_helpers.py` | Indian Rupee formatting (`fmt_inr()`), percentage formatting (`fmt_pct()`), dark Plotly theme builders (`plotly_layout()`, `monthly_bar_chart()`, `category_pie_chart()`, `line_trend_chart()`), CSS loader, and `empty_state()`. |
| **Database** | `src/utils/database.py` | Authoritative SQLite connection factory (`get_connection()`), path resolution (`get_db_path()` supporting `ArthaLens_DB_PATH`), schema DDL & migrations (`initialize_database()`), and bulk/single CRUD helpers. |
| **Ingestion** | `src/ingestion/loader.py` | Reads `.csv` (`utf-8-sig`, `utf-8`, `latin-1`, `cp1252`; `,`, `;`, `\t`, `\|`) and `.xlsx`/`.xls` (`openpyxl`), scans up to 20 pre-header metadata rows (Bank C), and enforces a 50 MB limit. |
| **Ingestion** | `src/ingestion/column_mapper.py` | Fingerprints column headers into `bank_a`, `bank_b`, `bank_c`, or `generic` profiles and validates required canonical fields (`date`, `description`, and either `debit`/`credit` or `amount_single`). |
| **Ingestion** | `src/ingestion/validator.py` | Parses 10 date formats and 3 datetime formats into ISO `YYYY-MM-DD`, strips currency symbols/commas from amounts, validates positive values and `DR`/`CR` flags, and returns `(valid_rows, invalid_rows)`. |
| **Ingestion** | `src/ingestion/pipeline.py` | `ingest_file()` and `ingest_sample_dataset()` orchestrate load → map → validate → register batch → clean → fingerprint → deduplicate → bulk insert, returning an `ImportResult`. |
| **Cleaning** | `src/cleaning/cleaner.py` | Normalizes whitespace/casing into `description_clean` (preserving `description_raw`), detects payment methods (`UPI`, `IMPS`, `NEFT`, `RTGS`, `POS`, `ATM`, `BBPS`, etc.), and calls merchant normalization. |
| **Cleaning** | `src/cleaning/merchant_normalizer.py` | Applies 185 priority-ordered regex rules across gateway prefixes (`PAYTM*`, `PHONEPE*`, `GPAY*`, `BHIM*`, `BHARATPE*`), UPI slash/dash formats, and order IDs; leaves P2P transfers with `merchant_name = None`. |
| **Cleaning** | `src/cleaning/deduplicator.py` | Computes deterministic `SHA-256(user_id || file_name || date || description_raw.upper().strip() || round(amount, 2))` fingerprints and splits batches into `unique`, `intra_batch_dupes`, and `db_dupes`. |
| **Categorization** | `src/categorization/categorizer.py` | Applies 99 priority-ordered regex rules across 18 categories, P2P heuristic (`_is_p2p()`), credit-to-income fallback, and ATM-to-cash heuristic. `apply_categories_to_db()` updates rows where `is_manual_override = 0`. |
| **Categorization** | `src/categorization/manual_correction.py` | Verifies row ownership (`user_id`), updates `category_id`, sets `is_manual_override = 1`, records audit history in `category_corrections`, and supports `revert_correction()`. |
| **Analytics** | `src/analytics/financial.py` | Computes `financial_overview()`, `monthly_summary()`, `category_spending()`, `top_merchants()`, `payment_method_distribution()`, `month_over_month_change()`, `daily_spending()`, `income_breakdown()`, and `cash_flow_summary()`. |
| **Analytics** | `src/analytics/multiuser.py` | Computes per-user isolated summaries and anonymized cross-user comparisons (`User A`, `User B`, `User C`) without exposing raw transaction descriptions in aggregate outputs. |
| **Detection** | `src/detection/recurring.py` | Two-tier detection: Tier 1 monthly-bucket analysis (`>= 3` distinct months, minimum monthly amount `CV <= 0.3`) and Tier 2 weekly interval analysis (`7–10` day median interval, `CV <= 0.5`). |
| **Detection** | `src/detection/anomaly.py` | Runs per-category IQR (`Q3 + 1.5 * IQR`), per-category Z-score (`Z >= 3.0`), and global IQR (excluding `is_recurring = 1`), assigning `high`/`medium`/`low` review priority from global 99th/95th percentiles. |

*(Note: `src/reporting/` currently contains only `__init__.py` as a placeholder for future report-export extensions.)*

---

## 3. End-to-End Data Flow

1. **Upload / Sample Trigger (`pages/7_Data_Management.py`):** User uploads a CSV/XLSX file (checked against `.csv`/`.xlsx`/`.xls` extensions and `_MAX_UPLOAD_BYTES = 50 MB`) or triggers a sample load.
2. **Ingestion Pipeline (`ingest_file()`):**
   - Loads bytes into a raw DataFrame and identifies bank format.
   - Maps columns and separates valid rows from invalid rows (e.g., bank footer summaries).
   - Logs a batch record in `data_sources` and `upload_batches`.
   - Cleans descriptions, infers payment method, normalizes merchants, computes SHA-256 `source_fingerprint`, and filters intra-batch and existing DB duplicates.
   - Inserts unique transactions via `INSERT OR IGNORE INTO transactions`.
3. **Post-Import Intelligence:** Immediately after a successful import on Page 7, ArthaLens invokes `apply_categories_to_db(conn, user_id)`, `detect_recurring(conn, user_id)`, and `detect_anomalies(conn, user_id)`.
4. **Live Querying & Interaction:** Pages 1–6 query SQLite parameterized by `WHERE user_id = ?`, render Plotly figures and Streamlit dataframes, and support browser CSV export (Page 3), manual category overrides (Page 3), recurring re-detection (Page 4), and anomaly acknowledgement (Page 5).

---

## 4. Database Interaction & Concurrency

- **Centralized Connection Factory:** All application modules open SQLite via `get_connection()` or `initialize_database()` in `src/utils/database.py`.
- **SQLite Pragmas:** Every connection sets:
  - `PRAGMA foreign_keys = ON;`
  - `PRAGMA journal_mode = WAL;` (allows concurrent readers alongside atomic writers)
  - `PRAGMA busy_timeout = 5000;` (retries SQLite locks up to 5 seconds)
- **Resource Caching & Invalidation:** Streamlit pages cache their DB connection with `@st.cache_resource` and call `st.cache_resource.clear()` + `st.rerun()` after mutations (manual corrections, anomaly acknowledgements, imports, deletions).
- **Disposable Database Mode:** Setting `ArthaLens_DB_PATH=/path/to/demo.db` directs `get_db_path()` across `app.py` and all 7 pages to use an isolated SQLite file instead of `database/arthalens.db`.

---

## 5. Key Design Decisions

| Decision | Implementation Rationale |
|---|---|
| **Transfers excluded from totals** | Transactions classified as `Transfers` (`category_type = 'transfer'`) are excluded from both income and expense sums so P2P/internal transfers never inflate spending. |
| **Source-aware SHA-256 fingerprints** | Including `user_id` and `source_file_name` prevents collisions across different users or distinct bank exports while strictly blocking duplicate re-imports of the same file. |
| **Subscription-proxy `is_recurring = 1`** | Only the minimum-amount transaction per calendar month for a recurring merchant is flagged `is_recurring = 1` (BUG-004 fix), keeping unusually large variable orders (e.g., dining/groceries) detectable by global anomaly IQR. |
| **Global IQR excludes recurring charges** | Regular rent, SIP, and subscription charges are excluded from the global IQR expense pool so predictable high-value commitments do not cause systematic false-positive alerts. |
| **Manual override preservation** | Manual corrections write `is_manual_override = 1`; `apply_categories_to_db()` re-evaluates rule updates only on rows with `is_manual_override = 0`. |

---

## 6. Actual Architectural Limitations

- **No authentication or multi-tenant server security:** Profile switching in the sidebar is a demonstration selector (`st.session_state["selected_user"]`), not authenticated access control.
- **Single-node local SQLite:** Designed for local single-user or demo sessions, not high-concurrency multi-user production deployment.
- **Deterministic & statistical only:** Categorization uses regex rules (no trained ML classifier) and anomaly detection requires `>= 3` transactions per category.
- **INR and CSV/XLSX only:** No live bank API integrations, multi-currency conversion, or PDF statement parsing.
