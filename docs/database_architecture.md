# ArthaLens Database Architecture

## 1. Engine & Storage Location

- **Database Engine:** SQLite 3 (Python standard library `sqlite3`)
- **Default Production Path:** `ArthaLens/database/arthalens.db` (excluded from Git via `.gitignore`)
- **Configurable Override:** Set the `ArthaLens_DB_PATH` environment variable to point `app.py` and all seven pages at a disposable or alternate SQLite database via `get_db_path()` in `src/utils/database.py`.
- **Connection Settings (`get_connection()`):**
  - `PRAGMA foreign_keys = ON;`
  - `PRAGMA journal_mode = WAL;`
  - `PRAGMA busy_timeout = 5000;`
  - `row_factory = sqlite3.Row`

---

## 2. Entity-Relationship Diagram

Verified directly against the DDL in `src/utils/database.py`:

```mermaid
erDiagram
    users ||--o{ upload_batches : "uploads"
    data_sources ||--o{ upload_batches : "originates"
    users ||--o{ transactions : "owns"
    data_sources ||--o{ transactions : "sourced_from"
    upload_batches ||--o{ transactions : "imported_in"
    categories ||--o{ transactions : "classifies"
    categories ||--o{ merchant_rules : "maps_to"
    users ||--o{ recurring_payments : "has"
    transactions ||--o{ anomaly_results : "flagged_as"
    users ||--o{ anomaly_results : "scoped_to"
    transactions ||--o{ category_corrections : "corrected_by"
    categories ||--o{ category_corrections : "new_category_id"

    users {
        TEXT user_id PK
        TEXT display_name
        INTEGER is_synthetic
        TEXT created_at
    }

    categories {
        INTEGER category_id PK
        TEXT name UK
        TEXT category_type
        TEXT description
    }

    data_sources {
        INTEGER source_id PK
        TEXT name
        TEXT source_type
        TEXT format_name
        TEXT created_at
    }

    upload_batches {
        INTEGER batch_id PK
        TEXT user_id FK
        INTEGER source_id FK
        TEXT file_name
        INTEGER total_rows
        INTEGER valid_rows
        INTEGER duplicate_rows
        INTEGER invalid_rows
        TEXT imported_at
    }

    transactions {
        INTEGER transaction_id PK
        TEXT user_id FK
        INTEGER source_id FK
        INTEGER upload_batch_id FK
        TEXT transaction_date
        TEXT description_raw
        TEXT description_clean
        TEXT merchant_name
        REAL amount
        TEXT currency
        TEXT transaction_type
        INTEGER category_id FK
        TEXT payment_method
        TEXT transaction_status
        REAL balance
        INTEGER is_recurring
        INTEGER is_anomaly
        TEXT source_fingerprint UK
        TEXT created_at
        INTEGER is_manual_override
    }

    merchant_rules {
        INTEGER rule_id PK
        TEXT pattern
        TEXT merchant_name
        INTEGER category_id FK
        TEXT payment_method
        INTEGER priority
        INTEGER is_active
    }

    recurring_payments {
        INTEGER id PK
        TEXT user_id FK
        TEXT merchant_name
        REAL median_amount
        TEXT frequency
        REAL median_interval_days
        INTEGER occurrence_count
        TEXT last_date
        TEXT detection_note
        TEXT detected_at
    }

    anomaly_results {
        INTEGER id PK
        INTEGER transaction_id FK
        TEXT user_id FK
        TEXT detection_method
        REAL score
        REAL threshold_used
        TEXT review_priority
        TEXT detection_note
        TEXT detected_at
    }

    category_corrections {
        INTEGER id PK
        INTEGER transaction_id FK
        TEXT user_id
        INTEGER old_category_id
        INTEGER new_category_id FK
        TEXT corrected_at
        TEXT note
    }
```

---

## 3. Table Responsibilities & Constraints

| Table | Primary Key | Foreign Keys & Unique Constraints | Responsibility |
|---|---|---|---|
| `users` | `user_id` | — | Stores user/demo profiles (`is_synthetic` defaults to `1`). |
| `categories` | `category_id` | `name UNIQUE`; `category_type CHECK('expense','income','transfer','other')` | Seeded with 18 predefined spending, income, transfer, and fallback categories via `INSERT OR IGNORE`. |
| `data_sources` | `source_id` | `source_type CHECK('csv','xlsx','sample','synthetic')` | Registers uploaded files and sample sources along with detected format (`bank_a`, `bank_b`, `bank_c`, `generic`). |
| `upload_batches` | `batch_id` | `user_id -> users(user_id)`, `source_id -> data_sources(source_id)` | Tracks import history (`total_rows`, `valid_rows`, `duplicate_rows`, `invalid_rows`, `imported_at`). |
| `transactions` | `transaction_id` | `user_id -> users`, `source_id -> data_sources`, `upload_batch_id -> upload_batches`, `category_id -> categories`; `source_fingerprint UNIQUE`; `amount > 0`; `transaction_type CHECK('debit','credit')` | Central ledger storing raw and cleaned descriptions, normalized merchant, amount, category, flags (`is_recurring`, `is_anomaly`, `is_manual_override`), and dedup fingerprint. |
| `merchant_rules` | `rule_id` | `category_id -> categories(category_id)` | Optional DB-backed merchant rule schema (active regex rules currently reside in `merchant_normalizer.py` and `categorizer.py`). |
| `recurring_payments` | `id` | `user_id -> users(user_id)`; `frequency CHECK('weekly','monthly','irregular',NULL)` | Stores detected recurring merchant groups per user with median amount, interval, occurrence count, last date, and detection note. |
| `anomaly_results` | `id` | `transaction_id -> transactions`, `user_id -> users`; `UNIQUE(transaction_id, user_id)`; `detection_method CHECK('IQR','Z-score')`; `review_priority CHECK('high','medium','low',NULL)` | Stores flagged outlier transactions with statistical score, threshold, review priority, and evidence note. |
| `category_corrections` | `id` | `transaction_id -> transactions`, `new_category_id -> categories` (`user_id` stored as `TEXT NOT NULL`, `old_category_id` nullable) | Audit trail of manual category overrides applied via `manual_correction.py` / Transaction Explorer. |

---

## 4. Indexes

Defined in `_INDEXES` in `src/utils/database.py`:

- `idx_txn_user_id` on `transactions(user_id)`
- `idx_txn_date` on `transactions(transaction_date)`
- `idx_txn_category` on `transactions(category_id)`
- `idx_txn_merchant` on `transactions(merchant_name)`
- `idx_txn_type` on `transactions(transaction_type)`
- `idx_txn_fingerprint` on `transactions(source_fingerprint)`
- `idx_recurring_user` on `recurring_payments(user_id)`
- `idx_anomaly_txn` on `anomaly_results(transaction_id)`
- `idx_anomaly_unique` (`UNIQUE`) on `anomaly_results(transaction_id, user_id)`
- `idx_batch_user` on `upload_batches(user_id)`
- `idx_corrections_txn` on `category_corrections(transaction_id)`
- `idx_corrections_user` on `category_corrections(user_id)`

---

## 5. Deduplication & Data Persistence

### Deduplication Mechanism
1. `src/cleaning/deduplicator.py` computes a 64-character hex digest for every validated row:
   `SHA-256(user_id || "||" || source_file_name || "||" || transaction_date || "||" || description_raw.upper().strip() || "||" || round(amount, 2))`.
2. `ingest_file()` first checks existing fingerprints for that `user_id` and removes intra-batch duplicates via `mark_duplicates()`.
3. `insert_transactions_bulk()` executes `INSERT OR IGNORE INTO transactions (...)`, relying on `transactions.source_fingerprint UNIQUE` as the final database-level enforcement guard.

### Persistence & Deletion Ordering
- `initialize_database()` is idempotent (`CREATE TABLE IF NOT EXISTS`, `CREATE INDEX IF NOT EXISTS`, `INSERT OR IGNORE`), and automatically runs backward-compatible migrations (`ALTER TABLE transactions ADD COLUMN is_manual_override` if absent, plus `idx_anomaly_unique`).
- Because child foreign keys (`anomaly_results.transaction_id`, `category_corrections.transaction_id`) do not define `ON DELETE CASCADE`, user data deletion in `pages/7_Data_Management.py` executes inside a single atomic `with conn:` block deleting child tables first:
  1. `DELETE FROM anomaly_results WHERE user_id=?`
  2. `DELETE FROM recurring_payments WHERE user_id=?`
  3. `DELETE FROM category_corrections WHERE user_id=?`
  4. `DELETE FROM transactions WHERE user_id=?`
- Manual category overrides write `is_manual_override = 1` on `transactions` so re-running `apply_categories_to_db()` updates only automatically categorized rows (`is_manual_override = 0`).
