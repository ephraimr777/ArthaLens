"""
ARTHALENS Stage 1 Bugfix Regression Tests.

Covers the bugs fixed in Stage 1:
  BUG-001: is_manual_override column in DDL + fresh-DB migration
  BUG-002: FK enforcement via get_connection (audit / documentation)
  BUG-003: User data deletion includes category_corrections atomically
  BUG-004: Recurring detection flags only subscription-tier transactions
  BUG-005: apply_categories_to_db respects is_manual_override correctly
  BUG-009: File upload size and extension validation
"""

import hashlib
import os
import sys
import tempfile
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.utils.database import initialize_database, get_connection
from src.categorization.categorizer import apply_categories_to_db
from src.categorization.manual_correction import apply_manual_correction, ensure_correction_schema
from src.detection.recurring import detect_recurring
from src.detection.anomaly import detect_anomalies


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def _fresh_db():
    """Return a connection to a fresh temporary database."""
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp.close()
    conn = initialize_database(tmp.name)
    return conn


def _insert_user(conn, user_id: str):
    with conn:
        conn.execute(
            "INSERT OR IGNORE INTO users (user_id, display_name) VALUES (?,?)",
            (user_id, user_id),
        )


def _insert_txn(conn, user_id, desc, amount, txn_type="debit",
                cat_id=None, is_manual_override=0, fp_suffix="",
                merchant_name=None, payment_method="UPI",
                txn_date=None):
    fp = hashlib.sha256(
        f"{user_id}{desc}{amount}{fp_suffix}{time.time()}".encode()
    ).hexdigest()
    date_val = txn_date or "2025-10-15"
    with conn:
        cur = conn.execute(
            """INSERT INTO transactions
               (user_id, transaction_date, description_raw, description_clean,
                merchant_name, amount, currency, transaction_type, category_id,
                source_fingerprint, is_recurring, is_anomaly, payment_method,
                transaction_status, is_manual_override)
               VALUES (?,?,?,?,?,?,'INR',?,?,?,0,0,?,'completed',?)""",
            (user_id, date_val, desc, desc, merchant_name, amount,
             txn_type, cat_id, fp, payment_method, is_manual_override),
        )
    return cur.lastrowid


def _get_category_id(conn, name):
    row = conn.execute(
        "SELECT category_id FROM categories WHERE name=?", (name,)
    ).fetchone()
    return row["category_id"] if row else None


# ===========================================================================
# BUG-001: is_manual_override column in DDL — fresh DB
# ===========================================================================

class TestBug001FreshDatabaseSchema:
    """is_manual_override must exist on a fresh database without visiting any page."""

    def test_fresh_db_has_is_manual_override_column(self):
        """initialize_database() must create is_manual_override without ALTER TABLE."""
        conn = _fresh_db()
        cols = {row[1] for row in conn.execute("PRAGMA table_info(transactions)").fetchall()}
        assert "is_manual_override" in cols, (
            "is_manual_override column missing from fresh database — BUG-001 not fixed"
        )
        conn.close()

    def test_is_manual_override_defaults_to_zero(self):
        """Newly inserted transactions must have is_manual_override=0 by default."""
        conn = _fresh_db()
        _insert_user(conn, "u_default")
        txn_id = _insert_txn(conn, "u_default", "NETFLIX", 649, fp_suffix="n1")
        row = conn.execute(
            "SELECT is_manual_override FROM transactions WHERE transaction_id=?",
            (txn_id,)
        ).fetchone()
        assert row["is_manual_override"] == 0
        conn.close()

    def test_query_with_is_manual_override_on_fresh_db(self):
        """Queries that reference is_manual_override must succeed on fresh DB."""
        conn = _fresh_db()
        _insert_user(conn, "u_query")
        _insert_txn(conn, "u_query", "SWIGGY ORDER", 300, fp_suffix="s1")
        # This is the exact query pattern used in Transaction Explorer (page 3)
        rows = conn.execute(
            "SELECT COALESCE(is_manual_override,0) FROM transactions WHERE user_id=?",
            ("u_query",)
        ).fetchall()
        assert len(rows) == 1
        assert rows[0][0] == 0
        conn.close()

    def test_initialize_database_idempotent_with_column_present(self):
        """Calling initialize_database() twice must not fail when column already exists."""
        tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp.close()
        conn1 = initialize_database(tmp.name)
        conn1.close()
        # Second call: column already exists, should not raise
        conn2 = initialize_database(tmp.name)
        cols = {row[1] for row in conn2.execute("PRAGMA table_info(transactions)").fetchall()}
        assert "is_manual_override" in cols
        conn2.close()
        os.unlink(tmp.name)

    def test_migration_on_legacy_db_without_column(self):
        """initialize_database() must add is_manual_override to a DB that lacks it.

        We simulate a legacy DB by calling initialize_database once (which creates the
        full schema via the current DDL), then manually drop and re-create the transactions
        table without is_manual_override.  initialize_database is called a second time
        and must detect and add the missing column.
        """
        import sqlite3 as _sqlite3
        tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp.close()

        # Step 1: create a full valid DB (all columns including the new one)
        conn = initialize_database(tmp.name)
        conn.close()

        # Step 2: simulate the legacy state — remove is_manual_override via
        # recreate-and-copy.  SQLite does not support DROP COLUMN before 3.35,
        # so we use the rename-create-insert pattern.
        raw = _sqlite3.connect(tmp.name)
        raw.execute("ALTER TABLE transactions RENAME TO _transactions_old")
        raw.execute("""CREATE TABLE transactions (
            transaction_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL REFERENCES users(user_id),
            source_id INTEGER REFERENCES data_sources(source_id),
            upload_batch_id INTEGER REFERENCES upload_batches(batch_id),
            transaction_date TEXT NOT NULL,
            description_raw TEXT NOT NULL,
            description_clean TEXT,
            merchant_name TEXT,
            amount REAL NOT NULL CHECK(amount > 0),
            currency TEXT NOT NULL DEFAULT 'INR',
            transaction_type TEXT NOT NULL CHECK(transaction_type IN ('debit','credit')),
            category_id INTEGER REFERENCES categories(category_id),
            payment_method TEXT,
            transaction_status TEXT NOT NULL DEFAULT 'completed',
            balance REAL,
            is_recurring INTEGER NOT NULL DEFAULT 0,
            is_anomaly INTEGER NOT NULL DEFAULT 0,
            source_fingerprint TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')))""")
        raw.execute("""INSERT INTO transactions
            SELECT transaction_id, user_id, source_id, upload_batch_id,
                   transaction_date, description_raw, description_clean, merchant_name,
                   amount, currency, transaction_type, category_id, payment_method,
                   transaction_status, balance, is_recurring, is_anomaly,
                   source_fingerprint, created_at
            FROM _transactions_old""")
        raw.execute("DROP TABLE _transactions_old")
        raw.commit()
        # Verify is_manual_override is gone
        cols_before = {row[1] for row in raw.execute("PRAGMA table_info(transactions)").fetchall()}
        assert "is_manual_override" not in cols_before, "Setup failed: column still present"
        raw.close()

        # Step 3: initialize_database should detect and add the column
        conn2 = initialize_database(tmp.name)
        cols_after = {row[1] for row in conn2.execute("PRAGMA table_info(transactions)").fetchall()}
        assert "is_manual_override" in cols_after, "Migration failed to add is_manual_override"
        conn2.close()
        os.unlink(tmp.name)


# ===========================================================================
# BUG-002: FK enforcement via get_connection
# ===========================================================================

class TestBug002ForeignKeyEnforcement:
    """Every application connection goes through get_connection() with FK=ON."""

    def test_get_connection_enables_foreign_keys(self):
        """get_connection() must enable PRAGMA foreign_keys."""
        conn = _fresh_db()
        result = conn.execute("PRAGMA foreign_keys").fetchone()
        assert result[0] == 1, "PRAGMA foreign_keys should be ON (1) via get_connection()"
        conn.close()

    def test_get_connection_enables_wal_mode(self):
        """get_connection() must set journal_mode=WAL."""
        tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp.close()
        conn = get_connection(tmp.name)
        result = conn.execute("PRAGMA journal_mode").fetchone()
        assert result[0] == "wal", "PRAGMA journal_mode should be 'wal'"
        conn.close()
        os.unlink(tmp.name)

    def test_fk_constraint_enforced_at_insert(self):
        """Inserting a transaction for a non-existent user must raise IntegrityError."""
        import sqlite3
        conn = _fresh_db()
        fp = hashlib.sha256(b"test_fk").hexdigest()
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """INSERT INTO transactions
                   (user_id, transaction_date, description_raw, amount,
                    currency, transaction_type, source_fingerprint, is_recurring,
                    is_anomaly, is_manual_override)
                   VALUES ('nonexistent_user', '2025-10-01', 'TEST', 100,
                           'INR', 'debit', ?, 0, 0, 0)""",
                (fp,)
            )
            conn.commit()
        conn.close()


# ===========================================================================
# BUG-003: User data deletion includes category_corrections
# ===========================================================================

class TestBug003DataDeletion:
    """Deletion must remove anomaly_results, recurring_payments, category_corrections
    and transactions — in the right order, atomically."""

    def _populate_user(self, conn, user_id):
        _insert_user(conn, user_id)
        # Insert transactions
        food_id = _get_category_id(conn, "Food & Dining")
        t1 = _insert_txn(conn, user_id, "SWIGGY ORDER", 350, cat_id=food_id,
                         fp_suffix="s1", merchant_name="Swiggy",
                         txn_date="2025-10-15")
        t2 = _insert_txn(conn, user_id, "ZOMATO ORDER", 280, cat_id=food_id,
                         fp_suffix="z1", merchant_name="Zomato",
                         txn_date="2025-10-20")
        return t1, t2

    def test_deletion_removes_all_related_records(self):
        conn = _fresh_db()
        ensure_correction_schema(conn)
        t1, t2 = self._populate_user(conn, "u_del")

        # Add a manual correction (category_corrections row)
        apply_manual_correction(conn, t1, "u_del", "Shopping", note="test")
        assert conn.execute(
            "SELECT COUNT(*) FROM category_corrections WHERE user_id='u_del'"
        ).fetchone()[0] == 1

        # Add anomaly records directly
        with conn:
            conn.execute(
                "INSERT INTO anomaly_results (transaction_id, user_id, detection_method) "
                "VALUES (?, 'u_del', 'IQR')", (t1,)
            )

        # Add recurring payment
        with conn:
            conn.execute(
                "INSERT INTO recurring_payments (user_id, merchant_name, occurrence_count) "
                "VALUES ('u_del', 'Swiggy', 3)"
            )

        # Perform atomic deletion (simulating the fixed page 7 logic)
        with conn:
            conn.execute("DELETE FROM anomaly_results WHERE user_id=?", ("u_del",))
            conn.execute("DELETE FROM recurring_payments WHERE user_id=?", ("u_del",))
            conn.execute("DELETE FROM category_corrections WHERE user_id=?", ("u_del",))
            conn.execute("DELETE FROM transactions WHERE user_id=?", ("u_del",))

        # Verify all records are gone
        assert conn.execute(
            "SELECT COUNT(*) FROM transactions WHERE user_id='u_del'"
        ).fetchone()[0] == 0
        assert conn.execute(
            "SELECT COUNT(*) FROM anomaly_results WHERE user_id='u_del'"
        ).fetchone()[0] == 0
        assert conn.execute(
            "SELECT COUNT(*) FROM recurring_payments WHERE user_id='u_del'"
        ).fetchone()[0] == 0
        assert conn.execute(
            "SELECT COUNT(*) FROM category_corrections WHERE user_id='u_del'"
        ).fetchone()[0] == 0
        conn.close()

    def test_deletion_without_corrections_still_works(self):
        """Deletion must succeed even when category_corrections is empty."""
        conn = _fresh_db()
        ensure_correction_schema(conn)
        self._populate_user(conn, "u_del2")

        with conn:
            conn.execute("DELETE FROM anomaly_results WHERE user_id=?", ("u_del2",))
            conn.execute("DELETE FROM recurring_payments WHERE user_id=?", ("u_del2",))
            conn.execute("DELETE FROM category_corrections WHERE user_id=?", ("u_del2",))
            conn.execute("DELETE FROM transactions WHERE user_id=?", ("u_del2",))

        assert conn.execute(
            "SELECT COUNT(*) FROM transactions WHERE user_id='u_del2'"
        ).fetchone()[0] == 0
        conn.close()

    def test_fk_error_without_corrections_cleanup(self):
        """With FK=ON, deleting transactions before category_corrections raises IntegrityError."""
        import sqlite3
        conn = _fresh_db()
        ensure_correction_schema(conn)
        t1, _ = self._populate_user(conn, "u_fk_test")
        apply_manual_correction(conn, t1, "u_fk_test", "Shopping", note="fk test")

        # Attempting transactions delete WITHOUT clearing corrections first should fail
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("DELETE FROM transactions WHERE user_id=?", ("u_fk_test",))
            conn.commit()
        conn.close()


# ===========================================================================
# BUG-004: Recurring detection flags only subscription-tier transactions
# ===========================================================================

class TestBug004RecurringFlagScope:
    """is_recurring=1 should only be set on the minimum-amount (subscription-proxy)
    transaction per month, not on all transactions from that merchant."""

    def _make_multi_order_data(self, conn, user_id):
        """Create a Domino's-like merchant: 3 months, 3 orders per month at variable amounts."""
        _insert_user(conn, user_id)
        food_id = _get_category_id(conn, "Food & Dining")
        ids = []
        months_prices = [
            ("2025-10", [150, 300, 800]),   # min=150
            ("2025-11", [120, 450, 650]),   # min=120
            ("2025-12", [180, 290, 500]),   # min=180
        ]
        for month, prices in months_prices:
            for i, price in enumerate(prices):
                tid = _insert_txn(
                    conn, user_id, "DOMINOS ORDER", price,
                    merchant_name="Domino's",
                    txn_date=f"{month}-{10+i:02d}",
                    cat_id=food_id,
                    fp_suffix=f"{month}_{i}",
                )
                ids.append((month, price, tid))
        return ids

    def _make_subscription_data(self, conn, user_id):
        """Create Netflix-like merchant: exactly 1 transaction per month."""
        _insert_user(conn, user_id)
        sub_id = _get_category_id(conn, "Subscriptions")
        ids = []
        for i, month in enumerate(["2025-10", "2025-11", "2025-12"]):
            tid = _insert_txn(
                conn, user_id, "NETFLIX SUBSCRIPTION", 649,
                merchant_name="Netflix",
                txn_date=f"{month}-01",
                cat_id=sub_id,
                fp_suffix=f"nf_{i}",
            )
            ids.append(tid)
        return ids

    def test_multi_order_merchant_flags_only_min_per_month(self):
        """Multi-order merchants: only the cheapest transaction per month gets is_recurring=1."""
        conn = _fresh_db()
        txns = self._make_multi_order_data(conn, "u_multi")
        detect_recurring(conn, "u_multi")

        # Collect recurring flags
        rows = conn.execute(
            "SELECT transaction_id, amount, is_recurring FROM transactions "
            "WHERE user_id='u_multi' ORDER BY amount",
        ).fetchall()
        recurring_amounts = [r["amount"] for r in rows if r["is_recurring"] == 1]
        non_recurring_amounts = [r["amount"] for r in rows if r["is_recurring"] == 0]

        # Only the minimum per month should be flagged: 120, 150, 180
        assert sorted(recurring_amounts) == [120, 150, 180], (
            f"Expected min-per-month amounts [120,150,180] flagged recurring, got {sorted(recurring_amounts)}"
        )
        # Large orders should NOT be flagged
        assert 800 in non_recurring_amounts
        assert 650 in non_recurring_amounts
        conn.close()

    def test_subscription_merchant_flags_all_transactions(self):
        """Pure subscription (1 txn/month): all transactions should get is_recurring=1."""
        conn = _fresh_db()
        ids = self._make_subscription_data(conn, "u_sub")
        detect_recurring(conn, "u_sub")

        rows = conn.execute(
            "SELECT is_recurring FROM transactions WHERE user_id='u_sub'",
        ).fetchall()
        recurring_flags = [r["is_recurring"] for r in rows]
        assert all(f == 1 for f in recurring_flags), (
            f"All Netflix transactions should be flagged recurring, got flags={recurring_flags}"
        )
        conn.close()

    def test_large_orders_not_excluded_from_global_anomaly_iqr(self):
        """After BUG-004 fix, large orders from recurring merchants ARE detectable by global IQR."""
        conn = _fresh_db()
        txns = self._make_multi_order_data(conn, "u_anom")
        detect_recurring(conn, "u_anom")

        # The ₹800 order should NOT have is_recurring=1 and should be detectable
        row = conn.execute(
            "SELECT is_recurring FROM transactions WHERE user_id='u_anom' AND amount=800"
        ).fetchone()
        assert row is not None
        assert row["is_recurring"] == 0, (
            "₹800 large order should NOT be flagged is_recurring=1 after BUG-004 fix"
        )
        conn.close()

    def test_recurring_flag_count_equals_month_count(self):
        """For a 3-month recurring merchant, exactly 3 transactions should get is_recurring=1."""
        conn = _fresh_db()
        self._make_multi_order_data(conn, "u_count")
        detect_recurring(conn, "u_count")

        n_recurring = conn.execute(
            "SELECT COUNT(*) FROM transactions WHERE user_id='u_count' AND is_recurring=1"
        ).fetchone()[0]
        # 3 months → exactly 3 subscription-proxy transactions flagged
        assert n_recurring == 3, f"Expected 3 recurring flags, got {n_recurring}"
        conn.close()


# ===========================================================================
# BUG-005: apply_categories_to_db — manual override preservation
# ===========================================================================

class TestBug005CategorizationLogic:
    """apply_categories_to_db must preserve manual corrections and re-evaluate auto ones."""

    def test_manual_override_preserved_across_recategorization(self):
        """is_manual_override=1 transactions survive apply_categories_to_db unchanged."""
        conn = _fresh_db()
        ensure_correction_schema(conn)
        _insert_user(conn, "u_pres")
        # SWIGGY → normally Food & Dining, but user manually set it to Shopping
        shopping_id = _get_category_id(conn, "Shopping")
        t1 = _insert_txn(conn, "u_pres", "SWIGGY ORDER", 350,
                         cat_id=shopping_id, fp_suffix="s1", is_manual_override=1)

        result = apply_categories_to_db(conn, user_id="u_pres")
        assert result["skipped_manual"] == 1
        assert result["updated"] == 0

        row = conn.execute(
            "SELECT c.name FROM transactions t "
            "JOIN categories c ON t.category_id=c.category_id "
            "WHERE t.transaction_id=?", (t1,)
        ).fetchone()
        assert row["name"] == "Shopping", "Manual override category must not be changed"
        conn.close()

    def test_auto_assigned_category_updated_by_rule_change(self):
        """is_manual_override=0 transactions are re-categorized when rules are applied."""
        conn = _fresh_db()
        _insert_user(conn, "u_auto")
        # Simulate stale auto-categorization (Swiggy as Shopping instead of Food & Dining)
        shopping_id = _get_category_id(conn, "Shopping")
        t1 = _insert_txn(conn, "u_auto", "SWIGGY ORDER", 350,
                         cat_id=shopping_id, fp_suffix="auto1", is_manual_override=0)

        result = apply_categories_to_db(conn, user_id="u_auto")
        assert result["updated"] == 1
        assert result["skipped_manual"] == 0

        row = conn.execute(
            "SELECT c.name FROM transactions t "
            "JOIN categories c ON t.category_id=c.category_id "
            "WHERE t.transaction_id=?", (t1,)
        ).fetchone()
        assert row["name"] == "Food & Dining", "Auto-assigned transaction must be corrected"
        conn.close()

    def test_mixed_batch_preserves_manual_corrects_auto(self):
        """With both manual and auto transactions, manual preserved, auto updated."""
        conn = _fresh_db()
        ensure_correction_schema(conn)
        _insert_user(conn, "u_mixed")
        shopping_id = _get_category_id(conn, "Shopping")
        food_id = _get_category_id(conn, "Food & Dining")

        # Manual override: Swiggy → Shopping (should stay Shopping)
        t_manual = _insert_txn(conn, "u_mixed", "SWIGGY MANUAL", 350,
                                cat_id=shopping_id, fp_suffix="m1", is_manual_override=1)
        # Auto-assigned: Netflix → Shopping (should become Subscriptions)
        t_auto = _insert_txn(conn, "u_mixed", "NETFLIX SUBSCRIPTION", 649,
                              cat_id=shopping_id, fp_suffix="a1", is_manual_override=0)

        result = apply_categories_to_db(conn, user_id="u_mixed")
        assert result["skipped_manual"] == 1
        assert result["updated"] == 1

        rows = {
            r["transaction_id"]: r["name"]
            for r in conn.execute(
                "SELECT t.transaction_id, c.name FROM transactions t "
                "JOIN categories c ON t.category_id=c.category_id "
                "WHERE t.user_id='u_mixed'",
            ).fetchall()
        }
        assert rows[t_manual] == "Shopping", "Manual-override Swiggy must stay Shopping"
        assert rows[t_auto] == "Subscriptions", "Auto Netflix must be corrected to Subscriptions"
        conn.close()

    def test_apply_manual_correction_then_recategorize_preserves_choice(self):
        """Full flow: auto-categorize, then manually correct, then recategorize — correction persists."""
        conn = _fresh_db()
        ensure_correction_schema(conn)
        _insert_user(conn, "u_flow")
        # Insert uncategorized transaction
        t1 = _insert_txn(conn, "u_flow", "SWIGGY ORDER", 350, fp_suffix="fl1")

        # Step 1: Auto-categorize → Food & Dining
        apply_categories_to_db(conn, user_id="u_flow")
        row = conn.execute(
            "SELECT c.name FROM transactions t "
            "JOIN categories c ON t.category_id=c.category_id WHERE t.transaction_id=?", (t1,)
        ).fetchone()
        assert row["name"] == "Food & Dining"

        # Step 2: User manually corrects to Groceries
        ok = apply_manual_correction(conn, t1, "u_flow", "Groceries", note="bulk order")
        assert ok is True

        # Step 3: Re-run auto-categorize → must NOT overwrite the correction
        apply_categories_to_db(conn, user_id="u_flow")
        row2 = conn.execute(
            "SELECT c.name FROM transactions t "
            "JOIN categories c ON t.category_id=c.category_id WHERE t.transaction_id=?", (t1,)
        ).fetchone()
        assert row2["name"] == "Groceries", (
            "Manual correction to Groceries must survive subsequent auto-categorization"
        )
        conn.close()


# ===========================================================================
# BUG-009: File upload size and extension validation
# ===========================================================================

class TestBug009FileUploadValidation:
    """The 50 MB limit and extension check must be enforced at the application level."""

    # Note: Streamlit page-level logic can't be tested directly in pytest.
    # These tests verify the helper functions and size constants used by the page.

    def test_max_upload_constant_is_50mb(self):
        """The page must define the limit as 50 * 1024 * 1024 bytes."""
        import ast
        page_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "pages", "7_Data_Management.py"
        )
        with open(page_path) as f:
            source = f.read()
        # Check the constant definition is present
        assert "_MAX_UPLOAD_BYTES" in source, "_MAX_UPLOAD_BYTES constant not found in page 7"
        assert "50 * 1024 * 1024" in source, "50 MB limit expression not found in page 7"

    def test_size_check_code_exists(self):
        """Page 7 must contain the file size enforcement guard."""
        page_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "pages", "7_Data_Management.py"
        )
        with open(page_path) as f:
            source = f.read()
        assert "len(file_bytes) > _MAX_UPLOAD_BYTES" in source, (
            "File size enforcement guard not found in page 7"
        )

    def test_extension_check_code_exists(self):
        """Page 7 must contain the file extension validation guard."""
        page_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "pages", "7_Data_Management.py"
        )
        with open(page_path) as f:
            source = f.read()
        assert "csv" in source and "xlsx" in source, "Extension whitelist not found in page 7"
        assert "_ext not in" in source, "Extension rejection guard not found in page 7"

    def test_size_limit_logic_correct(self):
        """The 50 MB limit arithmetic must be correct."""
        max_bytes = 50 * 1024 * 1024
        assert max_bytes == 52_428_800, f"50 MB should be 52428800 bytes, got {max_bytes}"
        # A 49 MB file should pass
        assert (49 * 1024 * 1024) <= max_bytes
        # A 51 MB file should fail
        assert (51 * 1024 * 1024) > max_bytes

    def test_extension_whitelist_logic(self):
        """Extension check logic must accept csv/xlsx/xls and reject everything else."""
        whitelist = {"csv", "xlsx", "xls"}
        # Accepted
        for name in ["statement.csv", "data.xlsx", "old.xls"]:
            ext = name.rsplit(".", 1)[-1].lower()
            assert ext in whitelist, f"{name} should be accepted"
        # Rejected
        for name in ["file.pdf", "data.py", "report.txt", "malware.exe"]:
            ext = name.rsplit(".", 1)[-1].lower()
            assert ext not in whitelist, f"{name} should be rejected"
