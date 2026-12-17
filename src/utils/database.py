"""
ARTHALENS — SQLite database utilities.

Handles:
- Database initialization and schema creation (8 core tables)
- Primary keys, foreign keys, indexes, integrity constraints
- Parameterized SQL for all data-changing operations
- Connection management (thread-safe single-file SQLite)
- Seed data for categories and merchant rules
"""

import sqlite3
import os
import shutil
import logging
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

# Canonical database location — always inside the project database directory.
_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DB_PATH = _REPO_ROOT / "database" / "arthalens.db"
DEMO_DB_PATH = _REPO_ROOT / "database" / "arthalens_demo.db"


def get_db_path() -> Path:
    """Return the active SQLite DB path from the ARTHALENS override or canonical DB_PATH."""
    env_override = (
        os.environ.get("ARTHALENS_DB_PATH", "").strip()
        or os.environ.get("FINVISTA_DB_PATH", "").strip()
    )
    return Path(env_override) if env_override else DB_PATH


# ---------------------------------------------------------------------------
# DDL — table definitions
# ---------------------------------------------------------------------------

_DDL_USERS = """
CREATE TABLE IF NOT EXISTS users (
    user_id       TEXT PRIMARY KEY,
    display_name  TEXT,
    is_synthetic  INTEGER NOT NULL DEFAULT 1,
    created_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
"""

_DDL_CATEGORIES = """
CREATE TABLE IF NOT EXISTS categories (
    category_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    name           TEXT NOT NULL UNIQUE,
    category_type  TEXT NOT NULL CHECK(category_type IN ('expense','income','transfer','other')),
    description    TEXT
);
"""

_DDL_DATA_SOURCES = """
CREATE TABLE IF NOT EXISTS data_sources (
    source_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    name         TEXT NOT NULL,
    source_type  TEXT NOT NULL CHECK(source_type IN ('csv','xlsx','sample','synthetic')),
    format_name  TEXT,
    created_at   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
"""

_DDL_UPLOAD_BATCHES = """
CREATE TABLE IF NOT EXISTS upload_batches (
    batch_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id        TEXT NOT NULL REFERENCES users(user_id),
    source_id      INTEGER NOT NULL REFERENCES data_sources(source_id),
    file_name      TEXT NOT NULL,
    total_rows     INTEGER NOT NULL DEFAULT 0,
    valid_rows     INTEGER NOT NULL DEFAULT 0,
    duplicate_rows INTEGER NOT NULL DEFAULT 0,
    invalid_rows   INTEGER NOT NULL DEFAULT 0,
    imported_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
"""

_DDL_TRANSACTIONS = """
CREATE TABLE IF NOT EXISTS transactions (
    transaction_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id             TEXT NOT NULL REFERENCES users(user_id),
    source_id           INTEGER REFERENCES data_sources(source_id),
    upload_batch_id     INTEGER REFERENCES upload_batches(batch_id),
    transaction_date    TEXT NOT NULL,
    description_raw     TEXT NOT NULL,
    description_clean   TEXT,
    merchant_name       TEXT,
    amount              REAL NOT NULL CHECK(amount > 0),
    currency            TEXT NOT NULL DEFAULT 'INR',
    transaction_type    TEXT NOT NULL CHECK(transaction_type IN ('debit','credit')),
    category_id         INTEGER REFERENCES categories(category_id),
    payment_method      TEXT,
    transaction_status  TEXT NOT NULL DEFAULT 'completed',
    balance             REAL,
    is_recurring        INTEGER NOT NULL DEFAULT 0,
    is_anomaly          INTEGER NOT NULL DEFAULT 0,
    source_fingerprint  TEXT NOT NULL UNIQUE,
    created_at          TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    is_manual_override  INTEGER NOT NULL DEFAULT 0
);
"""

_DDL_MERCHANT_RULES = """
CREATE TABLE IF NOT EXISTS merchant_rules (
    rule_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    pattern        TEXT NOT NULL,
    merchant_name  TEXT NOT NULL,
    category_id    INTEGER REFERENCES categories(category_id),
    payment_method TEXT,
    priority       INTEGER NOT NULL DEFAULT 100,
    is_active      INTEGER NOT NULL DEFAULT 1
);
"""

_DDL_RECURRING_PAYMENTS = """
CREATE TABLE IF NOT EXISTS recurring_payments (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id              TEXT NOT NULL REFERENCES users(user_id),
    merchant_name        TEXT NOT NULL,
    median_amount        REAL,
    frequency            TEXT CHECK(frequency IN ('weekly','monthly','irregular',NULL)),
    median_interval_days REAL,
    occurrence_count     INTEGER NOT NULL DEFAULT 0,
    last_date            TEXT,
    detection_note       TEXT,
    detected_at          TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
"""

_DDL_ANOMALY_RESULTS = """
CREATE TABLE IF NOT EXISTS anomaly_results (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    transaction_id   INTEGER NOT NULL REFERENCES transactions(transaction_id),
    user_id          TEXT NOT NULL REFERENCES users(user_id),
    detection_method TEXT NOT NULL CHECK(detection_method IN ('IQR','Z-score')),
    score            REAL,
    threshold_used   REAL,
    review_priority  TEXT CHECK(review_priority IN ('high','medium','low',NULL)),
    detection_note   TEXT,
    detected_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    UNIQUE(transaction_id, user_id)
);
"""

# BUG-013 fix: category_corrections must be part of core schema so that
# initialize_database() alone produces a fully functional database.
# Previously this table was only created by ensure_correction_schema() in
# manual_correction.py, which meant fresh databases would crash on the
# Data Management delete flow (DELETE FROM category_corrections) and on
# any call to apply_manual_correction() before the Transaction Explorer
# page had been visited.
_DDL_CATEGORY_CORRECTIONS = """
CREATE TABLE IF NOT EXISTS category_corrections (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    transaction_id  INTEGER NOT NULL REFERENCES transactions(transaction_id),
    user_id         TEXT NOT NULL,
    old_category_id INTEGER,
    new_category_id INTEGER NOT NULL REFERENCES categories(category_id),
    corrected_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    note            TEXT
);
"""

_OWNER_INTEGRITY_TRIGGERS = [
    """
    CREATE TRIGGER IF NOT EXISTS trg_anomaly_owner_insert
    BEFORE INSERT ON anomaly_results
    WHEN NOT EXISTS (
        SELECT 1 FROM transactions
        WHERE transaction_id = NEW.transaction_id AND user_id = NEW.user_id
    )
    BEGIN
        SELECT RAISE(ABORT, 'anomaly result user must own transaction');
    END;
    """,
    """
    CREATE TRIGGER IF NOT EXISTS trg_anomaly_owner_update
    BEFORE UPDATE OF transaction_id, user_id ON anomaly_results
    WHEN NOT EXISTS (
        SELECT 1 FROM transactions
        WHERE transaction_id = NEW.transaction_id AND user_id = NEW.user_id
    )
    BEGIN
        SELECT RAISE(ABORT, 'anomaly result user must own transaction');
    END;
    """,
    """
    CREATE TRIGGER IF NOT EXISTS trg_correction_owner_insert
    BEFORE INSERT ON category_corrections
    WHEN NOT EXISTS (
        SELECT 1 FROM transactions
        WHERE transaction_id = NEW.transaction_id AND user_id = NEW.user_id
    )
    BEGIN
        SELECT RAISE(ABORT, 'correction user must own transaction');
    END;
    """,
    """
    CREATE TRIGGER IF NOT EXISTS trg_correction_owner_update
    BEFORE UPDATE OF transaction_id, user_id ON category_corrections
    WHEN NOT EXISTS (
        SELECT 1 FROM transactions
        WHERE transaction_id = NEW.transaction_id AND user_id = NEW.user_id
    )
    BEGIN
        SELECT RAISE(ABORT, 'correction user must own transaction');
    END;
    """,
]

# ---------------------------------------------------------------------------
# Indexes
# ---------------------------------------------------------------------------

_INDEXES = [
    "CREATE INDEX IF NOT EXISTS idx_txn_user_id        ON transactions(user_id);",
    "CREATE INDEX IF NOT EXISTS idx_txn_date            ON transactions(transaction_date);",
    "CREATE INDEX IF NOT EXISTS idx_txn_category        ON transactions(category_id);",
    "CREATE INDEX IF NOT EXISTS idx_txn_merchant        ON transactions(merchant_name);",
    "CREATE INDEX IF NOT EXISTS idx_txn_type            ON transactions(transaction_type);",
    "CREATE INDEX IF NOT EXISTS idx_txn_fingerprint     ON transactions(source_fingerprint);",
    "CREATE INDEX IF NOT EXISTS idx_recurring_user      ON recurring_payments(user_id);",
    "CREATE INDEX IF NOT EXISTS idx_anomaly_txn         ON anomaly_results(transaction_id);",
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_anomaly_unique ON anomaly_results(transaction_id, user_id);",
    "CREATE INDEX IF NOT EXISTS idx_batch_user          ON upload_batches(user_id);",
    "CREATE INDEX IF NOT EXISTS idx_corrections_txn    ON category_corrections(transaction_id);",
    "CREATE INDEX IF NOT EXISTS idx_corrections_user   ON category_corrections(user_id);",
]

# ---------------------------------------------------------------------------
# Seed data — categories
# ---------------------------------------------------------------------------

_SEED_CATEGORIES = [
    ("Food & Dining",     "expense",  "Restaurants, cafes, quick service"),
    ("Groceries",         "expense",  "Supermarkets, online groceries, kirana"),
    ("Transportation",    "expense",  "Cab, auto, metro, fuel"),
    ("Shopping",          "expense",  "E-commerce, retail, clothing"),
    ("Housing & Rent",    "expense",  "Rent payments, maintenance"),
    ("Utilities",         "expense",  "Electricity, water, internet, mobile recharge"),
    ("Healthcare",        "expense",  "Pharmacy, hospital, lab tests"),
    ("Education",         "expense",  "Tuition, courses, books"),
    ("Entertainment",     "expense",  "Movies, events, gaming"),
    ("Travel",            "expense",  "Flights, hotels, trains"),
    ("Subscriptions",     "expense",  "Streaming, SaaS, memberships"),
    ("Personal Care",     "expense",  "Salon, gym, cosmetics"),
    ("Investments",       "expense",  "SIP, mutual funds, stocks, trading"),
    ("Transfers",         "transfer", "P2P transfers, internal bank transfers"),
    ("Refunds",           "income",   "Cashbacks, refunds, reversals"),
    ("Salary & Income",   "income",   "Salary, freelance, dividends"),
    ("Cash Withdrawals",  "expense",  "ATM withdrawals"),
    ("Other",             "other",    "Unclassified transactions"),
]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def get_connection(db_path: Optional[Path] = None) -> sqlite3.Connection:
    """Return a SQLite connection with foreign-key enforcement and WAL mode enabled.

    IMPORTANT — always use this function (or initialize_database) to open the
    database.  Never call sqlite3.connect() directly from application or page code:
    the sqlite3 module defaults to foreign_keys=OFF which would silently bypass FK
    constraints.  This function is the single authoritative connection factory for
    the entire application.
    """
    path = db_path or get_db_path()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    # Defensive: tell SQLite to retry for up to 5 s before raising
    # OperationalError("database is locked").  Python's sqlite3 module also
    # has its own 5-second timeout parameter but busy_timeout operates at the
    # SQLite C level and covers more lock types (including WAL write serialization).
    conn.execute("PRAGMA busy_timeout = 5000;")
    return conn


def ensure_working_database(
    db_path: Optional[Path] = None,
    demo_path: Optional[Path] = None,
) -> Path:
    """
    Ensure a local working database exists by copying the bundled demo
    database on first launch. An existing working database is never touched,
    and the demo file is never mutated (atomic copy via temp file).
    """
    target = Path(db_path) if db_path is not None else get_db_path()
    if target.exists():
        return target

    seed = Path(demo_path) if demo_path is not None else DEMO_DB_PATH
    if not seed.exists():
        raise FileNotFoundError(
            f"Working database not found at '{target}' and the demo database "
            f"is missing at '{seed}'. Restore 'database/arthalens_demo.db'."
        )

    target.parent.mkdir(parents=True, exist_ok=True)
    if target.resolve() == seed.resolve():
        return target

    tmp_target = target.with_name(f".{target.name}.init_tmp")
    try:
        shutil.copy2(seed, tmp_target)
        os.replace(tmp_target, target)
    finally:
        if tmp_target.exists():
            tmp_target.unlink(missing_ok=True)
    logger.info("Initialized working database at %s from %s", target, seed)
    return target


def initialize_database(
    db_path: Optional[Path] = None,
    *,
    seed_from_demo: Optional[bool] = None,
) -> sqlite3.Connection:
    """
    Create all tables, indexes and seed data if they don't already exist.
    Safe to call multiple times — uses CREATE IF NOT EXISTS throughout.
    Returns the open connection.

    Migration notes
    ---------------
    - is_manual_override was added to _DDL_TRANSACTIONS in Stage 1 bugfix.
      Existing databases that pre-date this change receive it via ALTER TABLE
      below, so backward compatibility is maintained without data loss.
    """
    is_memory = db_path is not None and str(db_path) == ":memory:"
    if not is_memory:
        target = Path(db_path) if db_path is not None else get_db_path()
        should_seed = (
            (target.resolve() == DB_PATH.resolve())
            if seed_from_demo is None
            else bool(seed_from_demo)
        )
        if should_seed and not target.exists():
            ensure_working_database(target)

    conn = get_connection(db_path)
    with conn:
        # Tables
        for ddl in [
            _DDL_USERS,
            _DDL_CATEGORIES,
            _DDL_DATA_SOURCES,
            _DDL_UPLOAD_BATCHES,
            _DDL_TRANSACTIONS,
            _DDL_MERCHANT_RULES,
            _DDL_RECURRING_PAYMENTS,
            _DDL_ANOMALY_RESULTS,
            _DDL_CATEGORY_CORRECTIONS,  # BUG-013: must be in core schema
        ]:
            conn.execute(ddl)

        # Indexes
        for idx_sql in _INDEXES:
            conn.execute(idx_sql)
        for trigger_sql in _OWNER_INTEGRITY_TRIGGERS:
            conn.execute(trigger_sql)

        # Seed categories (skip if already present)
        for name, ctype, desc in _SEED_CATEGORIES:
            conn.execute(
                "INSERT OR IGNORE INTO categories(name, category_type, description) VALUES (?,?,?)",
                (name, ctype, desc),
            )

        # --- Backward-compatibility migration (BUG-001 fix) ---
        # is_manual_override was originally added via ALTER TABLE in
        # manual_correction.ensure_correction_schema().  It is now part of
        # the canonical DDL above, but existing databases created before this
        # fix will not have the column.  Add it here if missing so that every
        # connection path works without visiting a specific page first.
        existing_cols = {
            row[1] for row in conn.execute("PRAGMA table_info(transactions)").fetchall()
        }
        if "is_manual_override" not in existing_cols:
            conn.execute(
                "ALTER TABLE transactions ADD COLUMN is_manual_override INTEGER NOT NULL DEFAULT 0"
            )
            logger.info("Migration: added is_manual_override column to transactions table.")

        # --- BUG-011 migration: add UNIQUE index on anomaly_results(transaction_id, user_id) ---
        # The UNIQUE constraint is now in the DDL for new databases.
        # For existing databases the _INDEXES list includes a UNIQUE index;
        # CREATE UNIQUE INDEX IF NOT EXISTS is idempotent so it runs safely here
        # (it will silently succeed even if the index already exists, and SQLite
        # will raise an error only if actual duplicate rows are found — which we
        # have already verified there are none).
        try:
            conn.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_anomaly_unique "
                "ON anomaly_results(transaction_id, user_id)"
            )
            logger.debug("Migration: ensured UNIQUE index on anomaly_results(transaction_id, user_id).")
        except Exception as exc:  # pragma: no cover
            # Only possible if duplicate rows somehow exist — log and continue.
            logger.warning("Migration: could not add anomaly_results UNIQUE index: %s", exc)

    logger.info("Database initialized at %s", db_path or get_db_path())
    return conn


def get_category_id(conn: sqlite3.Connection, name: str) -> Optional[int]:
    """Return category_id for the given category name, or None."""
    row = conn.execute(
        "SELECT category_id FROM categories WHERE name = ?", (name,)
    ).fetchone()
    return row["category_id"] if row else None


def get_or_create_user(
    conn: sqlite3.Connection,
    user_id: str,
    display_name: str = "",
    is_synthetic: int = 1,
) -> str:
    """Insert user if not exists. Returns user_id."""
    with conn:
        conn.execute(
            "INSERT OR IGNORE INTO users(user_id, display_name, is_synthetic) VALUES (?,?,?)",
            (user_id, display_name or user_id, is_synthetic),
        )
    return user_id


def get_or_create_source(
    conn: sqlite3.Connection,
    name: str,
    source_type: str,
    format_name: str = "",
) -> int:
    """Insert data_source if not exists (by name). Returns source_id."""
    row = conn.execute(
        "SELECT source_id FROM data_sources WHERE name = ?", (name,)
    ).fetchone()
    if row:
        return row["source_id"]
    with conn:
        cur = conn.execute(
            "INSERT INTO data_sources(name, source_type, format_name) VALUES (?,?,?)",
            (name, source_type, format_name),
        )
    return cur.lastrowid  # type: ignore[return-value]


def create_upload_batch(
    conn: sqlite3.Connection,
    user_id: str,
    source_id: int,
    file_name: str,
    total_rows: int = 0,
    valid_rows: int = 0,
    duplicate_rows: int = 0,
    invalid_rows: int = 0,
) -> int:
    """Insert an upload_batch record. Returns batch_id."""
    with conn:
        cur = conn.execute(
            """INSERT INTO upload_batches
               (user_id, source_id, file_name, total_rows, valid_rows, duplicate_rows, invalid_rows)
               VALUES (?,?,?,?,?,?,?)""",
            (user_id, source_id, file_name, total_rows, valid_rows, duplicate_rows, invalid_rows),
        )
    return cur.lastrowid  # type: ignore[return-value]


def update_batch_counts(
    conn: sqlite3.Connection,
    batch_id: int,
    total_rows: int,
    valid_rows: int,
    duplicate_rows: int,
    invalid_rows: int,
) -> None:
    """Update row counts on an existing upload batch."""
    with conn:
        conn.execute(
            """UPDATE upload_batches
               SET total_rows=?, valid_rows=?, duplicate_rows=?, invalid_rows=?
               WHERE batch_id=?""",
            (total_rows, valid_rows, duplicate_rows, invalid_rows, batch_id),
        )


def insert_transaction(conn: sqlite3.Connection, txn: dict) -> Optional[int]:
    """
    Insert a single transaction. Returns transaction_id or None on duplicate.
    Uses parameterized SQL exclusively.
    """
    sql = """
        INSERT INTO transactions (
            user_id, source_id, upload_batch_id,
            transaction_date, description_raw, description_clean,
            merchant_name, amount, currency, transaction_type,
            category_id, payment_method, transaction_status,
            balance, is_recurring, is_anomaly, source_fingerprint
        ) VALUES (
            :user_id, :source_id, :upload_batch_id,
            :transaction_date, :description_raw, :description_clean,
            :merchant_name, :amount, :currency, :transaction_type,
            :category_id, :payment_method, :transaction_status,
            :balance, :is_recurring, :is_anomaly, :source_fingerprint
        ) ON CONFLICT(source_fingerprint) DO NOTHING
    """
    with conn:
        cur = conn.execute(sql, txn)
    return cur.lastrowid if cur.rowcount > 0 else None  # type: ignore[return-value]


def insert_transactions_bulk(conn: sqlite3.Connection, txns: list) -> dict:
    """
    Bulk-insert a list of transaction dicts.
    Returns {'inserted': int, 'duplicates': int}.
    """
    inserted = 0
    duplicates = 0
    sql = """
        INSERT INTO transactions (
            user_id, source_id, upload_batch_id,
            transaction_date, description_raw, description_clean,
            merchant_name, amount, currency, transaction_type,
            category_id, payment_method, transaction_status,
            balance, is_recurring, is_anomaly, source_fingerprint
        ) VALUES (
            :user_id, :source_id, :upload_batch_id,
            :transaction_date, :description_raw, :description_clean,
            :merchant_name, :amount, :currency, :transaction_type,
            :category_id, :payment_method, :transaction_status,
            :balance, :is_recurring, :is_anomaly, :source_fingerprint
        ) ON CONFLICT(source_fingerprint) DO NOTHING
    """
    with conn:
        for txn in txns:
            cur = conn.execute(sql, txn)
            if cur.rowcount > 0:
                inserted += 1
            else:
                duplicates += 1
    return {"inserted": inserted, "duplicates": duplicates}


def get_all_tables(conn: sqlite3.Connection) -> list:
    """Return list of table names in the database."""
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
    ).fetchall()
    return [r["name"] for r in rows]


def get_table_info(conn: sqlite3.Connection, table: str) -> list:
    """Return column info for a table."""
    return conn.execute(f"PRAGMA table_info({table})").fetchall()


def transaction_count(conn: sqlite3.Connection, user_id: Optional[str] = None) -> int:
    """Count transactions, optionally filtered by user."""
    if user_id:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM transactions WHERE user_id=?", (user_id,)
        ).fetchone()
    else:
        row = conn.execute("SELECT COUNT(*) AS n FROM transactions").fetchone()
    return row["n"]


def get_transactions_df(conn: sqlite3.Connection, user_id: Optional[str] = None):
    """Return transactions as a pandas DataFrame."""
    import pandas as pd
    if user_id:
        sql = """
            SELECT t.*, c.name AS category_name, c.category_type
            FROM transactions t
            LEFT JOIN categories c ON t.category_id = c.category_id
            WHERE t.user_id = ?
            ORDER BY t.transaction_date
        """
        return pd.read_sql_query(sql, conn, params=(user_id,))
    else:
        sql = """
            SELECT t.*, c.name AS category_name, c.category_type
            FROM transactions t
            LEFT JOIN categories c ON t.category_id = c.category_id
            ORDER BY t.transaction_date
        """
        return pd.read_sql_query(sql, conn)


def fingerprint_exists(conn: sqlite3.Connection, fp: str) -> bool:
    """Check if a source_fingerprint already exists in transactions."""
    row = conn.execute(
        "SELECT 1 FROM transactions WHERE source_fingerprint=?", (fp,)
    ).fetchone()
    return row is not None


def delete_user_transactions(conn: sqlite3.Connection, user_id: str) -> int:
    """Delete all transactions for a user (for uploaded data management). Returns count deleted."""
    with conn:
        cur = conn.execute(
            "DELETE FROM transactions WHERE user_id=?", (user_id,)
        )
    return cur.rowcount
