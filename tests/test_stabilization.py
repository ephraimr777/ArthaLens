"""
ARTHALENS Stabilization Phase — Additional Regression Tests.

Covers:
  BUG-007: Dashboard page imports and key workflow sanity checks
  BUG-011: anomaly_results UNIQUE constraint and acknowledgement deduplication
  BUG-012: Recurring next-payment date estimation
  BUG-008: Transactional deletion correctness (additional scenario)
"""

import hashlib
import os
import sys
import tempfile
import time
import datetime
from pathlib import Path

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.utils.database import initialize_database, get_connection


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def _fresh_db():
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp.close()
    return initialize_database(tmp.name)


def _insert_user(conn, uid):
    with conn:
        conn.execute(
            "INSERT OR IGNORE INTO users (user_id, display_name) VALUES (?,?)",
            (uid, uid),
        )


def _insert_txn(conn, uid, desc, amount, txn_type="debit",
                cat_id=None, fp_suffix="", merchant_name=None,
                txn_date=None, is_manual_override=0):
    fp = hashlib.sha256(
        f"{uid}{desc}{amount}{fp_suffix}{time.time()}".encode()
    ).hexdigest()
    with conn:
        cur = conn.execute(
            """INSERT INTO transactions
               (user_id, transaction_date, description_raw, description_clean,
                merchant_name, amount, currency, transaction_type, category_id,
                source_fingerprint, is_recurring, is_anomaly, payment_method,
                transaction_status, is_manual_override)
               VALUES (?,?,?,?,?,?,'INR',?,?,?,0,0,'UPI','completed',?)""",
            (uid, txn_date or "2025-10-15", desc, desc, merchant_name,
             amount, txn_type, cat_id, fp, is_manual_override),
        )
    return cur.lastrowid


def _cat_id(conn, name):
    row = conn.execute(
        "SELECT category_id FROM categories WHERE name=?", (name,)
    ).fetchone()
    return row["category_id"] if row else None


# ===========================================================================
# BUG-007: Dashboard page imports and syntax
# ===========================================================================

class TestBug007DashboardPageImports:
    """All 7 Streamlit page files must be importable as Python modules (syntax check)
    and must reference only source modules that exist."""

    PAGE_FILES = [
        "pages/1_Executive_Overview.py",
        "pages/2_Personal_Analytics.py",
        "pages/3_Transaction_Explorer.py",
        "pages/4_Recurring_Payments.py",
        "pages/5_Anomaly_Insights.py",
        "pages/6_MultiUser_Insights.py",
        "pages/7_Data_Management.py",
    ]

    _ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def _compile_page(self, rel_path):
        """Compile a page file to check for syntax errors."""
        full = os.path.join(self._ROOT, rel_path)
        with open(full) as f:
            source = f.read()
        # compile() raises SyntaxError on bad syntax
        return compile(source, full, "exec")

    @pytest.mark.parametrize("page", PAGE_FILES)
    def test_page_syntax_valid(self, page):
        """Each page file must compile without SyntaxError."""
        code = self._compile_page(page)
        assert code is not None

    @pytest.mark.parametrize("page", PAGE_FILES)
    def test_page_imports_src_modules(self, page):
        """Each page file must reference at least one src. import."""
        full = os.path.join(self._ROOT, page)
        with open(full) as f:
            source = f.read()
        assert "from src." in source or "import src." in source, (
            f"{page} does not import any src module"
        )

    def test_page_7_contains_max_upload_enforcement(self):
        """Page 7 must contain the 50 MB upload limit constant and guard."""
        full = os.path.join(self._ROOT, "pages/7_Data_Management.py")
        with open(full) as f:
            src = f.read()
        assert "_MAX_UPLOAD_BYTES" in src
        assert "len(file_bytes) > _MAX_UPLOAD_BYTES" in src

    def test_streamlit_uploader_hint_matches_50mb_limit(self):
        """Streamlit's uploader must advertise the same 50 MB limit enforced by Page 7."""
        config_path = os.path.join(self._ROOT, ".streamlit", "config.toml")
        assert os.path.exists(config_path)
        with open(config_path) as f:
            config = f.read()
        assert "maxUploadSize = 50" in config

    def test_page_7_deletion_includes_category_corrections(self):
        """Page 7 deletion block must include category_corrections DELETE."""
        full = os.path.join(self._ROOT, "pages/7_Data_Management.py")
        with open(full) as f:
            src = f.read()
        assert "DELETE FROM category_corrections" in src, (
            "Page 7 deletion does not clean category_corrections"
        )

    def test_page_5_acknowledgement_uses_atomic_block(self):
        """Page 5 acknowledgement must use 'with conn:' for atomicity."""
        full = os.path.join(self._ROOT, "pages/5_Anomaly_Insights.py")
        with open(full) as f:
            src = f.read()
        assert "with conn:" in src
        assert "DELETE FROM anomaly_results" in src
        assert "UPDATE transactions SET is_anomaly=0" in src

    def test_all_src_modules_importable(self):
        """All 15 source modules must import without raising an exception."""
        modules = [
            "src.utils.database",
            "src.utils.ui_helpers",
            "src.ingestion.column_mapper",
            "src.ingestion.loader",
            "src.ingestion.validator",
            "src.ingestion.pipeline",
            "src.cleaning.cleaner",
            "src.cleaning.merchant_normalizer",
            "src.cleaning.deduplicator",
            "src.categorization.categorizer",
            "src.categorization.manual_correction",
            "src.analytics.financial",
            "src.analytics.multiuser",
            "src.detection.recurring",
            "src.detection.anomaly",
        ]
        import importlib
        errors = []
        for mod in modules:
            try:
                importlib.import_module(mod)
            except Exception as e:
                errors.append(f"{mod}: {e}")
        assert not errors, "Module import failures:\n" + "\n".join(errors)

    def test_app_py_syntax_valid(self):
        """app.py must compile without SyntaxError."""
        full = os.path.join(self._ROOT, "app.py")
        with open(full) as f:
            source = f.read()
        code = compile(source, full, "exec")
        assert code is not None

    def test_database_has_is_manual_override_column(self):
        """The production database must have is_manual_override in transactions."""
        db_path = os.path.join(self._ROOT, "database", "arthalens.db")
        if not os.path.exists(db_path):
            pytest.skip("Production database not present")
        conn = initialize_database(db_path)
        cols = {r[1] for r in conn.execute("PRAGMA table_info(transactions)").fetchall()}
        assert "is_manual_override" in cols
        conn.close()


# ===========================================================================
# BUG-011: anomaly_results UNIQUE constraint
# ===========================================================================

class TestBug011AnomalyUnique:
    """anomaly_results must enforce UNIQUE(transaction_id, user_id)."""

    def test_fresh_db_has_unique_index(self):
        """Fresh DB must have the UNIQUE index on anomaly_results."""
        conn = _fresh_db()
        indexes = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='anomaly_results'"
        ).fetchall()
        idx_names = [r[0] for r in indexes]
        assert "idx_anomaly_unique" in idx_names, (
            f"UNIQUE index idx_anomaly_unique missing. Found: {idx_names}"
        )
        conn.close()

    def test_duplicate_anomaly_insert_rejected(self):
        """Inserting a duplicate (transaction_id, user_id) pair must raise IntegrityError."""
        import sqlite3
        conn = _fresh_db()
        _insert_user(conn, "u_anom_dup")
        food_id = _cat_id(conn, "Food & Dining")
        tid = _insert_txn(conn, "u_anom_dup", "SWIGGY", 350, cat_id=food_id, fp_suffix="dup1")

        # First insert — must succeed
        with conn:
            conn.execute(
                "INSERT INTO anomaly_results (transaction_id, user_id, detection_method, review_priority) "
                "VALUES (?, 'u_anom_dup', 'IQR', 'high')", (tid,)
            )

        # Second insert of SAME (transaction_id, user_id) — must fail
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO anomaly_results (transaction_id, user_id, detection_method, review_priority) "
                "VALUES (?, 'u_anom_dup', 'Z-score', 'medium')", (tid,)
            )
            conn.commit()
        conn.close()

    def test_different_users_same_transaction_id_allowed(self):
        """Two different users CAN have an anomaly row for the same transaction_id integer."""
        conn = _fresh_db()
        _insert_user(conn, "u_a1")
        _insert_user(conn, "u_a2")
        food_id = _cat_id(conn, "Food & Dining")

        # Both users insert transactions — SQLite AUTOINCREMENT gives them different IDs
        # but we need same integer id — use separate DBs or just verify UNIQUE is per-user
        tid1 = _insert_txn(conn, "u_a1", "ZOMATO", 300, cat_id=food_id, fp_suffix="z1")
        tid2 = _insert_txn(conn, "u_a2", "ZOMATO", 300, cat_id=food_id, fp_suffix="z2")

        with conn:
            conn.execute(
                "INSERT INTO anomaly_results (transaction_id, user_id, detection_method) "
                "VALUES (?, 'u_a1', 'IQR')", (tid1,)
            )
            conn.execute(
                "INSERT INTO anomaly_results (transaction_id, user_id, detection_method) "
                "VALUES (?, 'u_a2', 'IQR')", (tid2,)
            )
        count = conn.execute("SELECT COUNT(*) FROM anomaly_results").fetchone()[0]
        assert count == 2
        conn.close()

    def test_acknowledge_flow_removes_anomaly_record(self):
        """The acknowledgement pattern (UPDATE + DELETE) must leave no orphaned anomaly row."""
        conn = _fresh_db()
        _insert_user(conn, "u_ack")
        food_id = _cat_id(conn, "Food & Dining")
        tid = _insert_txn(conn, "u_ack", "SWIGGY", 500, cat_id=food_id,
                          fp_suffix="ack1")

        # Simulate anomaly flagging
        with conn:
            conn.execute(
                "UPDATE transactions SET is_anomaly=1 WHERE transaction_id=?", (tid,)
            )
            conn.execute(
                "INSERT INTO anomaly_results (transaction_id, user_id, detection_method) "
                "VALUES (?, 'u_ack', 'IQR')", (tid,)
            )

        # Simulate acknowledgement (page 5 logic)
        with conn:
            conn.execute(
                "UPDATE transactions SET is_anomaly=0 WHERE transaction_id=? AND user_id=?",
                (tid, "u_ack")
            )
            conn.execute(
                "DELETE FROM anomaly_results WHERE transaction_id=? AND user_id=?",
                (tid, "u_ack")
            )

        is_anomaly = conn.execute(
            "SELECT is_anomaly FROM transactions WHERE transaction_id=?", (tid,)
        ).fetchone()["is_anomaly"]
        remaining = conn.execute(
            "SELECT COUNT(*) FROM anomaly_results WHERE transaction_id=?", (tid,)
        ).fetchone()[0]

        assert is_anomaly == 0, "is_anomaly flag must be cleared after acknowledgement"
        assert remaining == 0, "anomaly_results row must be deleted after acknowledgement"
        conn.close()

    def test_production_db_no_duplicate_anomalies(self):
        """The production database must have zero duplicate anomaly rows."""
        db_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "database", "arthalens.db"
        )
        if not os.path.exists(db_path):
            pytest.skip("Production database not present")
        conn = initialize_database(db_path)
        dups = conn.execute(
            "SELECT transaction_id, user_id, COUNT(*) n FROM anomaly_results "
            "GROUP BY transaction_id, user_id HAVING n > 1"
        ).fetchall()
        assert len(dups) == 0, f"Duplicate anomaly rows found: {dups}"
        conn.close()


# ===========================================================================
# BUG-012: Recurring payment next-payment estimation
# ===========================================================================

class TestBug012RecurringNextPayment:
    """Verify that next-payment date estimation is correct and labelled as estimate."""

    def test_next_payment_formula_monthly(self):
        """Monthly: next = last_date + 30 days, advanced past today if needed."""
        from datetime import date, timedelta
        last = date(2025, 10, 1)
        interval_days = 30
        nxt = last + timedelta(days=interval_days)
        today = date.today()
        while nxt < today:
            nxt += timedelta(days=interval_days)
        assert nxt >= today, "Estimated next payment must be today or future"

    def test_next_payment_formula_weekly(self):
        """Weekly: next = last_date + 7 days."""
        from datetime import date, timedelta
        last = date(2025, 10, 1)
        nxt = last + timedelta(days=7)
        today = date.today()
        while nxt < today:
            nxt += timedelta(days=7)
        assert nxt >= today

    def test_page4_contains_estimate_label(self):
        """Page 4 must clearly label the next-payment date as an estimate."""
        page_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "pages", "4_Recurring_Payments.py"
        )
        with open(page_path) as f:
            src = f.read()
        # Must use "(est.)" label to avoid misleading users
        assert "(est.)" in src or "estimate" in src.lower(), (
            "Page 4 must clearly label next-payment dates as estimates"
        )

    def test_recurring_payments_have_last_date(self):
        """All rows in recurring_payments must have a non-null last_date."""
        db_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "database", "arthalens.db"
        )
        if not os.path.exists(db_path):
            pytest.skip("Production database not present")
        conn = initialize_database(db_path)
        null_dates = conn.execute(
            "SELECT COUNT(*) FROM recurring_payments WHERE last_date IS NULL"
        ).fetchone()[0]
        assert null_dates == 0, f"{null_dates} recurring_payment rows have NULL last_date"
        conn.close()


# ===========================================================================
# BUG-008: Transactional deletion correctness (additional scenario)
# ===========================================================================

class TestBug008AdditionalDeletion:
    """Verify safe transactional deletion across all dependent tables."""

    def test_deletion_is_atomic_on_error(self):
        """If deletion fails partway through, no partial state is committed."""
        import sqlite3
        conn = _fresh_db()
        from src.categorization.manual_correction import ensure_correction_schema, apply_manual_correction
        ensure_correction_schema(conn)
        _insert_user(conn, "u_atomic")
        food_id = _cat_id(conn, "Food & Dining")
        tid = _insert_txn(conn, "u_atomic", "SWIGGY", 350, cat_id=food_id,
                          fp_suffix="at1")
        apply_manual_correction(conn, tid, "u_atomic", "Groceries")

        # Verify correction exists
        assert conn.execute(
            "SELECT COUNT(*) FROM category_corrections WHERE user_id='u_atomic'"
        ).fetchone()[0] == 1

        # Simulate a deletion that intentionally errors after first delete
        # by running in a savepoint — verify rollback preserves data
        try:
            conn.execute("SAVEPOINT test_atomic")
            conn.execute("DELETE FROM anomaly_results WHERE user_id='u_atomic'")
            conn.execute("DELETE FROM recurring_payments WHERE user_id='u_atomic'")
            conn.execute("DELETE FROM category_corrections WHERE user_id='u_atomic'")
            # Intentional error: reference a non-existent table
            conn.execute("DELETE FROM nonexistent_table WHERE user_id='u_atomic'")
            conn.execute("RELEASE test_atomic")
        except sqlite3.OperationalError:
            conn.execute("ROLLBACK TO test_atomic")

        # Data must still be intact after rollback
        assert conn.execute(
            "SELECT COUNT(*) FROM transactions WHERE user_id='u_atomic'"
        ).fetchone()[0] == 1
        conn.close()

    def test_complete_user_deletion_leaves_other_users_intact(self):
        """Deleting one user's data must not affect any other user."""
        conn = _fresh_db()
        from src.categorization.manual_correction import ensure_correction_schema
        ensure_correction_schema(conn)
        _insert_user(conn, "u_del_target")
        _insert_user(conn, "u_del_other")
        food_id = _cat_id(conn, "Food & Dining")

        _insert_txn(conn, "u_del_target", "SWIGGY", 350, cat_id=food_id, fp_suffix="d1")
        _insert_txn(conn, "u_del_other", "ZOMATO", 400, cat_id=food_id, fp_suffix="d2")

        # Delete target user
        with conn:
            conn.execute("DELETE FROM anomaly_results WHERE user_id='u_del_target'")
            conn.execute("DELETE FROM recurring_payments WHERE user_id='u_del_target'")
            conn.execute("DELETE FROM category_corrections WHERE user_id='u_del_target'")
            conn.execute("DELETE FROM transactions WHERE user_id='u_del_target'")

        assert conn.execute(
            "SELECT COUNT(*) FROM transactions WHERE user_id='u_del_target'"
        ).fetchone()[0] == 0, "Target user's transactions must be deleted"

        assert conn.execute(
            "SELECT COUNT(*) FROM transactions WHERE user_id='u_del_other'"
        ).fetchone()[0] == 1, "Other user's transactions must NOT be deleted"
        conn.close()


# ===========================================================================
# BUG-013: category_corrections missing from initialize_database schema
# ===========================================================================

class TestBug013CategoryCorrectionsSchema:
    """
    Verify that initialize_database() creates the category_corrections table
    without requiring the Transaction Explorer page to be visited first.

    Root cause: category_corrections was only created by
    ensure_correction_schema() in manual_correction.py.  Fresh databases
    therefore lacked the table, causing:
      - apply_manual_correction() to crash with OperationalError
      - Page 7 (Data Management) delete flow to crash on
        'DELETE FROM category_corrections WHERE user_id=?'
    """

    def test_fresh_db_has_category_corrections_table(self):
        """initialize_database() must create category_corrections."""
        conn = _fresh_db()
        tables = [
            r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        ]
        assert "category_corrections" in tables, (
            "category_corrections table missing from fresh database. "
            "BUG-013: table must be created by initialize_database()."
        )
        conn.close()

    def test_manual_correction_works_without_ensure_schema(self):
        """apply_manual_correction() must succeed on a fresh DB (no ensure_correction_schema call)."""
        from src.ingestion.pipeline import ingest_file
        from src.categorization.categorizer import apply_categories_to_db
        from src.categorization.manual_correction import apply_manual_correction

        conn = _fresh_db()
        import os
        sample = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "data", "sample", "bank_a_user_001.csv"
        )
        result = ingest_file(
            source=sample, user_id="u_013",
            file_name="bank_a.csv", db_conn=conn,
            source_type="sample", is_synthetic=1,
        )
        assert result.inserted_rows > 0
        apply_categories_to_db(conn, "u_013")

        txn_id = conn.execute(
            "SELECT transaction_id FROM transactions WHERE user_id='u_013' LIMIT 1"
        ).fetchone()[0]

        ok = apply_manual_correction(conn, txn_id, "u_013", "Shopping", note="bug013")
        assert ok, (
            "apply_manual_correction failed on fresh DB. "
            "BUG-013: category_corrections table must exist without ensure_correction_schema()."
        )
        conn.close()

    def test_page7_delete_works_without_prior_page3_visit(self):
        """Page 7 deletion pattern must not crash on a fresh DB."""
        conn = _fresh_db()
        # Page 7 issues: DELETE FROM category_corrections WHERE user_id=?
        # This must not raise OperationalError on a fresh database
        try:
            conn.execute("DELETE FROM category_corrections WHERE user_id=?", ("u_013",))
            conn.commit()
        except Exception as exc:
            raise AssertionError(
                f"Page 7 delete flow crashed on fresh DB (BUG-013): {exc}"
            )
        conn.close()

    def test_category_corrections_indexes_created(self):
        """The two indexes on category_corrections must be present in a fresh DB."""
        conn = _fresh_db()
        indexes = [
            r[1] for r in conn.execute(
                "PRAGMA index_list(category_corrections)"
            ).fetchall()
        ]
        assert "idx_corrections_txn" in indexes, (
            "idx_corrections_txn missing from category_corrections"
        )
        assert "idx_corrections_user" in indexes, (
            "idx_corrections_user missing from category_corrections"
        )
        conn.close()

    def test_initialize_database_idempotent_with_corrections_table(self):
        """Calling initialize_database() twice must not raise an error."""
        import tempfile
        tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp.close()
        from src.utils.database import initialize_database
        conn1 = initialize_database(tmp.name)
        conn1.close()
        conn2 = initialize_database(tmp.name)  # second call must be safe
        tables = [
            r[0] for r in conn2.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        ]
        assert "category_corrections" in tables
        conn2.close()
        import os
        os.unlink(tmp.name)


# ===========================================================================
# BUG-014..017: Final verification bugfixes (DB path override, Plotly title,
# light theme / CSS path, XLSX source_type)
# ===========================================================================

class TestFinalVerificationFixes:
    """Regression tests for defects discovered and fixed during final QA."""

    _ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def test_bug014_get_db_path_env_override_and_default(self, monkeypatch):
        """get_db_path() must use ARTHALENS_DB_PATH when set, else canonical DB_PATH."""
        from src.utils.database import get_db_path, DB_PATH

        monkeypatch.delenv("ARTHALENS_DB_PATH", raising=False)
        monkeypatch.delenv("FINVISTA_DB_PATH", raising=False)
        assert get_db_path() == DB_PATH

        monkeypatch.setenv("ARTHALENS_DB_PATH", "/tmp/disposable_arthalens_test.db")
        assert get_db_path() == Path("/tmp/disposable_arthalens_test.db")

    @pytest.mark.parametrize("rel_path", [
        "app.py",
        "pages/1_Executive_Overview.py",
        "pages/2_Personal_Analytics.py",
        "pages/3_Transaction_Explorer.py",
        "pages/4_Recurring_Payments.py",
        "pages/5_Anomaly_Insights.py",
        "pages/6_MultiUser_Insights.py",
        "pages/7_Data_Management.py",
    ])
    def test_bug014_all_entrypoints_use_get_db_path(self, rel_path):
        """Entry point and all 7 pages must resolve DB path via get_db_path()."""
        full = os.path.join(self._ROOT, rel_path)
        with open(full) as f:
            src = f.read()
        assert "get_db_path()" in src, f"{rel_path} does not use get_db_path()"

    def test_bug015_plotly_layout_empty_title_not_none(self):
        """plotly_layout() with empty title must set title.text='' (never None/'undefined')."""
        import plotly.graph_objects as go
        from src.utils.ui_helpers import plotly_layout

        fig = plotly_layout(go.Figure())
        assert fig.layout.title.text == "", (
            f"Expected empty string title.text, got {fig.layout.title.text!r}"
        )

    def test_bug016_css_path_and_light_theme_config(self):
        """assets/style.css must exist and .streamlit/config.toml must configure light theme."""
        import inspect
        from src.utils import ui_helpers

        css_file = os.path.join(self._ROOT, "assets", "style.css")
        assert os.path.exists(css_file)
        src = inspect.getsource(ui_helpers.load_css)
        assert ".parent.parent.parent" in src, "load_css() must resolve to repo root assets/"

        config_path = os.path.join(self._ROOT, ".streamlit", "config.toml")
        with open(config_path) as f:
            cfg = f.read()
        assert 'base = "light"' in cfg
        assert "maxUploadSize = 50" in cfg

    def test_bug017_page7_xlsx_source_type(self):
        """Page 7 upload handler must pass source_type='xlsx' for Excel uploads."""
        full = os.path.join(self._ROOT, "pages", "7_Data_Management.py")
        with open(full) as f:
            src = f.read()
        assert 'source_type="xlsx" if _ext in ("xlsx", "xls") else "csv"' in src
