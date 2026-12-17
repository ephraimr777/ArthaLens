"""
ARTHALENS Phase 1 test suite.

Tests:
  - Database: initialization, tables, FK, indexes, duplicate protection, user isolation
  - Column mapper: Bank A/B/C detection and mapping, generic mapping
  - Loader: CSV loading, XLSX loading, Bank C non-standard header, errors
  - Validator: valid rows, invalid dates, invalid amounts, missing fields
  - Cleaner: description cleaning, payment method detection
  - Merchant normalizer: known merchants, P2P detection, unknown
  - Deduplicator: fingerprint computation, intra-batch, DB-level dedup
  - Pipeline: Bank A/B/C imports, duplicate prevention, empty file, bad file
"""

import io
import pathlib
import sqlite3
import tempfile

import pandas as pd
import pytest

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture()
def tmp_db(tmp_path):
    """Provide a fresh initialized SQLite database for each test."""
    import sys, os
    sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
    from src.utils.database import initialize_database
    db_path = tmp_path / "test_arthalens.db"
    conn = initialize_database(db_path)
    yield conn, db_path
    conn.close()


@pytest.fixture()
def sample_dir():
    """Path to data/sample/."""
    return pathlib.Path(__file__).parent.parent / "data" / "sample"


# ===========================================================================
# DATABASE TESTS
# ===========================================================================

class TestDatabaseInit:
    def test_all_tables_created(self, tmp_db):
        conn, _ = tmp_db
        from src.utils.database import get_all_tables
        tables = get_all_tables(conn)
        required = {
            "users", "categories", "data_sources", "upload_batches",
            "transactions", "merchant_rules", "recurring_payments", "anomaly_results",
        }
        for t in required:
            assert t in tables, f"Table '{t}' not created"

    def test_18_categories_seeded(self, tmp_db):
        conn, _ = tmp_db
        rows = conn.execute("SELECT COUNT(*) FROM categories").fetchone()
        assert rows[0] == 18, f"Expected 18 categories, got {rows[0]}"

    def test_category_types_valid(self, tmp_db):
        conn, _ = tmp_db
        invalid = conn.execute(
            "SELECT name FROM categories WHERE category_type NOT IN ('expense','income','transfer','other')"
        ).fetchall()
        assert len(invalid) == 0, f"Invalid category types: {invalid}"

    def test_transactions_fk_to_users(self, tmp_db):
        conn, _ = tmp_db
        # Trying to insert a transaction with a non-existent user should fail
        import sqlite3 as _sqlite3
        with pytest.raises(_sqlite3.IntegrityError):
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute(
                """INSERT INTO transactions
                   (user_id, transaction_date, description_raw, amount, transaction_type, source_fingerprint)
                   VALUES ('nonexistent_user', '2025-10-01', 'TEST', 100.0, 'debit', 'fp_bad_user')"""
            )
            conn.commit()

    def test_child_records_cannot_cross_user_ownership(self, tmp_db):
        conn, _ = tmp_db
        from src.utils.database import get_or_create_user, get_category_id
        get_or_create_user(conn, "owner_a")
        get_or_create_user(conn, "owner_b")
        conn.execute(
            """INSERT INTO transactions
               (user_id, transaction_date, description_raw, amount, transaction_type, source_fingerprint)
               VALUES ('owner_a', '2025-10-01', 'TEST', 100, 'debit', 'fp_owner')"""
        )
        txn_id = conn.execute(
            "SELECT transaction_id FROM transactions WHERE source_fingerprint='fp_owner'"
        ).fetchone()[0]
        category_id = get_category_id(conn, "Groceries")

        with pytest.raises(sqlite3.IntegrityError, match="must own transaction"):
            conn.execute(
                """INSERT INTO anomaly_results (transaction_id, user_id, detection_method)
                   VALUES (?, 'owner_b', 'IQR')""",
                (txn_id,),
            )
        with pytest.raises(sqlite3.IntegrityError, match="must own transaction"):
            conn.execute(
                """INSERT INTO category_corrections
                   (transaction_id, user_id, new_category_id)
                   VALUES (?, 'owner_b', ?)""",
                (txn_id, category_id),
            )

    def test_fingerprint_unique_constraint(self, tmp_db):
        conn, _ = tmp_db
        from src.utils.database import get_or_create_user
        get_or_create_user(conn, "user_x")
        import sqlite3 as _sqlite3
        sql = """INSERT INTO transactions
                 (user_id, transaction_date, description_raw, amount, transaction_type, source_fingerprint)
                 VALUES ('user_x', '2025-10-01', 'TEST', 100.0, 'debit', 'fp_unique_001')"""
        conn.execute(sql)
        conn.commit()
        # Second insert with same fingerprint must silently ignore
        cur = conn.execute(
            "INSERT OR IGNORE INTO transactions "
            "(user_id, transaction_date, description_raw, amount, transaction_type, source_fingerprint) "
            "VALUES ('user_x', '2025-10-02', 'DIFFERENT', 200.0, 'credit', 'fp_unique_001')"
        )
        conn.commit()
        assert cur.rowcount == 0, "Duplicate fingerprint was inserted — UNIQUE constraint failed"

    def test_idempotent_initialization(self, tmp_db):
        """Calling initialize_database twice must not raise or duplicate data."""
        conn, db_path = tmp_db
        from src.utils.database import initialize_database
        conn2 = initialize_database(db_path)
        rows = conn2.execute("SELECT COUNT(*) FROM categories").fetchone()
        assert rows[0] == 18
        conn2.close()

    def test_indexes_created(self, tmp_db):
        conn, _ = tmp_db
        idx_rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='index' AND name LIKE 'idx_%'"
        ).fetchall()
        idx_names = {r[0] for r in idx_rows}
        required_idxs = {
            "idx_txn_user_id", "idx_txn_date", "idx_txn_fingerprint",
            "idx_txn_category", "idx_txn_merchant",
        }
        for idx in required_idxs:
            assert idx in idx_names, f"Index '{idx}' not found"

    def test_user_data_isolation(self, tmp_db):
        """Transactions for user_a are not visible in user_b queries."""
        conn, _ = tmp_db
        from src.utils.database import get_or_create_user, insert_transaction, transaction_count
        get_or_create_user(conn, "user_a")
        get_or_create_user(conn, "user_b")
        insert_transaction(conn, {
            "user_id": "user_a", "source_id": None, "upload_batch_id": None,
            "transaction_date": "2025-10-01", "description_raw": "TEST A",
            "description_clean": "TEST A", "merchant_name": None,
            "amount": 100.0, "currency": "INR", "transaction_type": "debit",
            "category_id": None, "payment_method": None,
            "transaction_status": "completed", "balance": None,
            "is_recurring": 0, "is_anomaly": 0, "source_fingerprint": "fp_a1",
        })
        assert transaction_count(conn, "user_a") == 1
        assert transaction_count(conn, "user_b") == 0

    def test_bulk_insert_ignores_only_fingerprint_conflicts(self, tmp_db):
        conn, _ = tmp_db
        from src.utils.database import get_or_create_user, insert_transactions_bulk
        get_or_create_user(conn, "user_insert")
        txn = {
            "user_id": "user_insert", "source_id": None, "upload_batch_id": None,
            "transaction_date": "2025-10-01", "description_raw": "TEST",
            "description_clean": "TEST", "merchant_name": None, "amount": 100.0,
            "currency": "INR", "transaction_type": "debit", "category_id": None,
            "payment_method": None, "transaction_status": "completed", "balance": None,
            "is_recurring": 0, "is_anomaly": 0, "source_fingerprint": "fp_insert",
        }
        assert insert_transactions_bulk(conn, [txn]) == {"inserted": 1, "duplicates": 0}
        assert insert_transactions_bulk(conn, [txn]) == {"inserted": 0, "duplicates": 1}

        invalid_txn = {**txn, "amount": -100.0, "source_fingerprint": "fp_invalid"}
        with pytest.raises(sqlite3.IntegrityError):
            insert_transactions_bulk(conn, [invalid_txn])


# ===========================================================================
# COLUMN MAPPER TESTS
# ===========================================================================

class TestColumnMapper:
    def test_detect_bank_a(self):
        from src.ingestion.column_mapper import detect_format
        cols = ["Date", "Description", "Debit", "Credit", "Balance"]
        assert detect_format(cols) == "bank_a"

    def test_detect_bank_b(self):
        from src.ingestion.column_mapper import detect_format
        cols = ["Txn Date", "Value Date", "Narration", "Withdrawal Amt", "Deposit Amt", "Closing Balance"]
        assert detect_format(cols) == "bank_b"

    def test_detect_bank_c(self):
        from src.ingestion.column_mapper import detect_format
        cols = ["Sl. No.", "Transaction Date", "Value Date", "Description",
                "Chq /Ref No.", "Amount", "Dr / Cr", "Balance", "Dr / Cr"]
        assert detect_format(cols) == "bank_c"

    def test_map_bank_a_columns(self):
        from src.ingestion.column_mapper import build_column_mapping
        cols = ["Date", "Description", "Debit", "Credit", "Balance"]
        mapping = build_column_mapping(cols, "bank_a")
        assert mapping["date"] == "Date"
        assert mapping["description"] == "Description"
        assert mapping["debit"] == "Debit"
        assert mapping["credit"] == "Credit"
        assert mapping["balance"] == "Balance"

    def test_map_bank_b_columns(self):
        from src.ingestion.column_mapper import build_column_mapping
        cols = ["Txn Date", "Value Date", "Narration", "Withdrawal Amt", "Deposit Amt", "Closing Balance"]
        mapping = build_column_mapping(cols, "bank_b")
        assert mapping["date"] == "Txn Date"
        assert mapping["description"] == "Narration"
        assert mapping["debit"] == "Withdrawal Amt"
        assert mapping["credit"] == "Deposit Amt"
        assert mapping["balance"] == "Closing Balance"

    def test_map_bank_c_columns(self):
        from src.ingestion.column_mapper import build_column_mapping
        # Bank C has Amount + Dr/Cr flag
        cols = ["Sl. No.", "Transaction Date", "Value Date", "Description",
                "Chq /Ref No.", "Amount", "Dr / Cr", "Balance"]
        mapping = build_column_mapping(cols, "bank_c")
        assert mapping["date"] == "Transaction Date"
        assert mapping["description"] == "Description"
        assert mapping["amount_single"] == "Amount"
        assert "dr_cr_flag" in mapping

    def test_validate_mapping_missing_date(self):
        from src.ingestion.column_mapper import validate_mapping
        mapping = {"description": "Narration", "debit": "Debit"}
        errors = validate_mapping(mapping, "bank_a")
        assert any("date" in e.lower() for e in errors)

    def test_validate_mapping_missing_amount(self):
        from src.ingestion.column_mapper import validate_mapping
        mapping = {"date": "Date", "description": "Description"}
        errors = validate_mapping(mapping, "bank_a")
        assert len(errors) > 0

    def test_validate_mapping_valid_bank_a(self):
        from src.ingestion.column_mapper import validate_mapping
        mapping = {"date": "Date", "description": "Description", "debit": "Debit", "credit": "Credit"}
        errors = validate_mapping(mapping, "bank_a")
        assert errors == []


# ===========================================================================
# LOADER TESTS
# ===========================================================================

class TestLoader:
    def _make_csv(self, content: str) -> bytes:
        return content.encode("utf-8")

    def test_load_bank_a_csv_from_file(self, sample_dir):
        from src.ingestion.loader import load_csv
        fpath = sample_dir / "bank_a_user_001.csv"
        df, fmt = load_csv(fpath, "bank_a_user_001.csv")
        assert fmt == "bank_a"
        assert len(df) == 471
        assert "Date" in df.columns
        assert "Description" in df.columns

    def test_load_bank_b_csv_from_file(self, sample_dir):
        from src.ingestion.loader import load_csv
        fpath = sample_dir / "bank_b_user_001.csv"
        df, fmt = load_csv(fpath, "bank_b_user_001.csv")
        assert fmt == "bank_b"
        assert len(df) == 471
        assert "Narration" in df.columns

    def test_load_bank_c_csv_non_standard_header(self, sample_dir):
        """bank_c has metadata rows before the transaction header."""
        from src.ingestion.loader import load_csv
        fpath = sample_dir / "bank_c_user_001.csv"
        df, fmt = load_csv(fpath, "bank_c_user_001.csv")
        # Should detect bank_c format with Amount + Dr/Cr columns
        assert fmt == "bank_c", f"Expected bank_c, got {fmt}"
        assert len(df) > 0
        # Must have an Amount column
        assert any("amount" in c.lower() for c in df.columns)

    def test_load_synthetic_12_month(self, sample_dir):
        from src.ingestion.loader import load_csv
        fpath = sample_dir / "synthetic_12_month_statement.csv"
        df, fmt = load_csv(fpath)
        assert len(df) == 2393
        assert fmt == "bank_a"

    def test_load_csv_from_bytes(self):
        from src.ingestion.loader import load_csv
        content = b"Date,Description,Debit,Credit,Balance\n2025-10-01,BLINKIT,500,,29500\n"
        df, fmt = load_csv(content, file_name="test.csv")
        assert len(df) == 1
        assert fmt == "bank_a"

    def test_malformed_data_rows_are_not_silently_skipped(self):
        from src.ingestion.loader import LoadError, load_csv
        content = (
            b"Statement metadata\n"
            b"Date,Description,Debit,Credit,Balance\n"
            b"2025-10-01,VALID,100,,900\n"
            b"2025-10-02,MALFORMED,100,,800,unexpected\n"
        )
        with pytest.raises(LoadError):
            load_csv(content, file_name="malformed.csv")

    def test_load_csv_from_stringio(self):
        from src.ingestion.loader import load_csv
        content = "Date,Description,Debit,Credit,Balance\n2025-10-01,BLINKIT,500,,29500\n"
        stream = io.BytesIO(content.encode())
        df, fmt = load_csv(stream, file_name="test.csv")
        assert len(df) == 1

    def test_unsupported_extension_raises(self, tmp_path):
        from src.ingestion.loader import UnsupportedFormatError, load_file
        fpath = tmp_path / "test.pdf"
        fpath.write_bytes(b"%PDF-1.4")
        with pytest.raises(UnsupportedFormatError):
            load_file(fpath, "test.pdf")

    def test_file_not_found_raises(self, tmp_path):
        from src.ingestion.loader import LoadError, load_csv
        with pytest.raises(LoadError):
            load_csv(tmp_path / "nonexistent.csv")

    def test_empty_csv_raises(self, tmp_path):
        from src.ingestion.loader import LoadError, load_csv
        fpath = tmp_path / "empty.csv"
        fpath.write_bytes(b"")
        with pytest.raises(LoadError):
            load_csv(fpath)

    def test_too_few_columns_raises(self):
        from src.ingestion.loader import LoadError, load_csv
        content = b"Col1,Col2\nA,B\n"
        with pytest.raises(LoadError):
            load_csv(content, file_name="narrow.csv")

    def test_load_xlsx_from_bytes(self):
        """Create a minimal XLSX in memory and load it."""
        from src.ingestion.loader import load_xlsx
        import openpyxl
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["Date", "Description", "Debit", "Credit", "Balance"])
        ws.append(["2025-10-01", "BLINKIT", "500", "", "29500"])
        ws.append(["2025-10-02", "ZOMATO", "200", "", "29300"])
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        df, fmt = load_xlsx(buf.read(), file_name="test.xlsx")
        assert len(df) == 2
        assert fmt == "bank_a"


# ===========================================================================
# VALIDATOR TESTS
# ===========================================================================

class TestValidator:
    def _df(self, rows, cols=None):
        cols = cols or ["Date", "Description", "Debit", "Credit", "Balance"]
        return pd.DataFrame(rows, columns=cols)

    def _mapping_a(self):
        return {
            "date": "Date", "description": "Description",
            "debit": "Debit", "credit": "Credit", "balance": "Balance"
        }

    def test_valid_debit_row(self):
        from src.ingestion.validator import validate_rows
        df = self._df([["2025-10-01", "BLINKIT", "500", "", "29500"]])
        valid, invalid = validate_rows(df, self._mapping_a(), user_id="user_x")
        assert len(valid) == 1
        assert len(invalid) == 0
        assert valid[0]["transaction_type"] == "debit"
        assert valid[0]["amount"] == 500.0
        assert valid[0]["transaction_date"] == "2025-10-01"

    def test_valid_credit_row(self):
        from src.ingestion.validator import validate_rows
        df = self._df([["2025-10-05", "SALARY", "", "35000", "64500"]])
        valid, invalid = validate_rows(df, self._mapping_a(), user_id="user_x")
        assert len(valid) == 1
        assert valid[0]["transaction_type"] == "credit"
        assert valid[0]["amount"] == 35000.0

    def test_missing_date_flagged(self):
        from src.ingestion.validator import validate_rows
        df = self._df([["", "BLINKIT", "500", "", "29500"]])
        valid, invalid = validate_rows(df, self._mapping_a(), user_id="user_x")
        assert len(invalid) == 1
        assert any("date" in e.lower() for e in invalid[0]["errors"])

    def test_invalid_date_format_flagged(self):
        from src.ingestion.validator import validate_rows
        df = self._df([["not-a-date", "BLINKIT", "500", "", ""]])
        valid, invalid = validate_rows(df, self._mapping_a(), user_id="user_x")
        assert len(invalid) == 1

    def test_missing_description_flagged(self):
        from src.ingestion.validator import validate_rows
        df = self._df([["2025-10-01", "", "500", "", "29500"]])
        valid, invalid = validate_rows(df, self._mapping_a(), user_id="user_x")
        assert len(invalid) == 1
        assert any("description" in e.lower() for e in invalid[0]["errors"])

    def test_missing_amount_flagged(self):
        from src.ingestion.validator import validate_rows
        df = self._df([["2025-10-01", "BLINKIT", "", "", "29500"]])
        valid, invalid = validate_rows(df, self._mapping_a(), user_id="user_x")
        assert len(invalid) == 1

    def test_multiple_date_formats_accepted(self):
        from src.ingestion.validator import validate_rows
        formats = [
            "02/10/2025",   # DD/MM/YYYY (bank_a)
            "02-10-2025",   # DD-MM-YYYY (bank_b)
            "2025-10-02",   # YYYY-MM-DD (synthetic)
            "02-10-2025 09:05:40",  # datetime (bank_c)
        ]
        for date_str in formats:
            df = self._df([[date_str, "TEST", "100", "", ""]])
            valid, invalid = validate_rows(df, self._mapping_a(), user_id="u")
            assert len(valid) == 1, f"Date '{date_str}' rejected: {invalid}"
            assert valid[0]["transaction_date"] == "2025-10-02"

    def test_bank_c_dr_cr_flag(self):
        from src.ingestion.validator import validate_rows
        cols = ["Transaction Date", "Description", "Chq /Ref No.", "Amount", "Dr / Cr", "Balance"]
        mapping = {
            "date": "Transaction Date",
            "description": "Description",
            "ref_no": "Chq /Ref No.",
            "amount_single": "Amount",
            "dr_cr_flag": "Dr / Cr",
            "balance": "Balance",
        }
        df = pd.DataFrame(
            [["01-09-2026 09:05:40", "BLINKIT", "REF001", "500", "DR", "45000"]],
            columns=cols,
        )
        valid, invalid = validate_rows(df, mapping, user_id="u")
        assert len(valid) == 1
        assert valid[0]["transaction_type"] == "debit"
        assert valid[0]["amount"] == 500.0

    def test_bank_c_cr_flag(self):
        from src.ingestion.validator import validate_rows
        cols = ["Transaction Date", "Description", "Amount", "Dr / Cr", "Balance"]
        mapping = {
            "date": "Transaction Date",
            "description": "Description",
            "amount_single": "Amount",
            "dr_cr_flag": "Dr / Cr",
            "balance": "Balance",
        }
        df = pd.DataFrame(
            [["01-09-2026", "SALARY", "35000", "CR", "80000"]],
            columns=cols,
        )
        valid, invalid = validate_rows(df, mapping, user_id="u")
        assert valid[0]["transaction_type"] == "credit"

    def test_amount_with_commas_accepted(self):
        from src.ingestion.validator import validate_rows
        df = self._df([["2025-10-01", "TEST", "1,500.00", "", ""]])
        valid, invalid = validate_rows(df, self._mapping_a(), user_id="u")
        assert len(valid) == 1
        assert valid[0]["amount"] == 1500.0

    def test_zero_amount_flagged(self):
        from src.ingestion.validator import validate_rows
        df = self._df([["2025-10-01", "TEST", "0", "", ""]])
        valid, invalid = validate_rows(df, self._mapping_a(), user_id="u")
        # Zero amount should be treated as missing/invalid
        assert len(invalid) == 1

    @pytest.mark.parametrize("amount", ["-500", "nan", "inf", "-inf"])
    def test_negative_and_non_finite_transaction_amounts_are_rejected(self, amount):
        from src.ingestion.validator import validate_rows
        df = self._df([["2025-10-01", "TEST", amount, "", ""]])
        valid, invalid = validate_rows(df, self._mapping_a(), user_id="u")
        assert valid == []
        assert len(invalid) == 1

    def test_zero_balance_is_preserved(self):
        from src.ingestion.validator import validate_rows
        df = self._df([["2025-10-01", "TEST", "100", "", 0]])
        valid, invalid = validate_rows(df, self._mapping_a(), user_id="u")
        assert invalid == []
        assert valid[0]["balance"] == 0.0

    def test_invalid_balance_is_rejected(self):
        from src.ingestion.validator import validate_rows
        df = self._df([["2025-10-01", "TEST", "100", "", "not-a-number"]])
        valid, invalid = validate_rows(df, self._mapping_a(), user_id="u")
        assert valid == []
        assert any("balance" in error.lower() for error in invalid[0]["errors"])

    def test_single_amount_without_dr_cr_flag_is_rejected(self):
        from src.ingestion.validator import validate_rows
        mapping = {
            "date": "Date", "description": "Description", "amount_single": "Amount",
        }
        df = pd.DataFrame(
            [["2025-10-01", "TEST", "100"]],
            columns=["Date", "Description", "Amount"],
        )
        valid, invalid = validate_rows(df, mapping, user_id="u")
        assert valid == []
        assert "Dr/Cr flag" in invalid[0]["errors"][0]

    def test_negative_single_amount_does_not_override_credit_flag(self):
        from src.ingestion.validator import validate_rows
        mapping = {
            "date": "Date", "description": "Description",
            "amount_single": "Amount", "dr_cr_flag": "Dr/Cr",
        }
        df = pd.DataFrame(
            [["2025-10-01", "TEST", "-100", "CR"]],
            columns=["Date", "Description", "Amount", "Dr/Cr"],
        )
        valid, invalid = validate_rows(df, mapping, user_id="u")
        assert valid == []
        assert "positive" in invalid[0]["errors"][0].lower()

    def test_multiple_rows_mixed_valid_invalid(self):
        from src.ingestion.validator import validate_rows
        df = self._df([
            ["2025-10-01", "BLINKIT",  "500",  "",       "29500"],  # valid debit
            ["2025-10-02", "SALARY",   "",     "35000",  "64500"],  # valid credit
            ["",           "MISSING",  "100",  "",       ""],        # invalid - no date
            ["2025-10-03", "",         "200",  "",       ""],        # invalid - no desc
        ])
        valid, invalid = validate_rows(df, self._mapping_a(), user_id="u")
        assert len(valid) == 2
        assert len(invalid) == 2


# ===========================================================================
# CLEANER TESTS
# ===========================================================================

class TestCleaner:
    def test_clean_description_strips_noise(self):
        from src.cleaning.cleaner import clean_description
        assert "DMART" in clean_description("PHONEPE*DMART")

    def test_clean_description_normalizes_case(self):
        from src.cleaning.cleaner import clean_description
        result = clean_description("zomato food order")
        assert result == result.upper()

    def test_detect_payment_method_upi(self):
        from src.cleaning.cleaner import detect_payment_method
        assert detect_payment_method("UPI/550316/NETFLIX") == "UPI"

    def test_detect_payment_method_pos(self):
        from src.cleaning.cleaner import detect_payment_method
        assert detect_payment_method("POS 9104 BLINKIT") == "POS"

    def test_detect_payment_method_neft(self):
        from src.cleaning.cleaner import detect_payment_method
        assert detect_payment_method("NEFT/EMPLOYER/SALARY") == "NEFT"

    def test_detect_payment_method_atm(self):
        from src.cleaning.cleaner import detect_payment_method
        assert detect_payment_method("ATM CASH WITHDRAWAL") == "ATM"

    def test_detect_payment_method_bbps(self):
        from src.cleaning.cleaner import detect_payment_method
        assert detect_payment_method("BBPS/ELECTRICITY/BESCOM") == "BBPS"

    def test_detect_payment_method_unknown(self):
        from src.cleaning.cleaner import detect_payment_method
        assert detect_payment_method("DOMINOS") is None

    def test_clean_rows_preserves_description_raw(self):
        from src.cleaning.cleaner import clean_rows
        rows = [{
            "user_id": "u1",
            "transaction_date": "2025-10-01",
            "description_raw": "UPI/550316/NETFLIX",
            "amount": 649.0,
            "transaction_type": "debit",
            "currency": "INR",
            "balance": None,
        }]
        cleaned = clean_rows(rows)
        assert cleaned[0]["description_raw"] == "UPI/550316/NETFLIX"

    def test_clean_rows_adds_merchant_name(self):
        from src.cleaning.cleaner import clean_rows
        rows = [{
            "user_id": "u1",
            "transaction_date": "2025-10-01",
            "description_raw": "UPI/550316/NETFLIX",
            "amount": 649.0,
            "transaction_type": "debit",
            "currency": "INR",
            "balance": None,
        }]
        cleaned = clean_rows(rows)
        assert cleaned[0]["merchant_name"] == "Netflix"

    def test_clean_rows_payment_method_set(self):
        from src.cleaning.cleaner import clean_rows
        rows = [{
            "user_id": "u1",
            "transaction_date": "2025-10-01",
            "description_raw": "BBPS/ELECTRICITY/BESCOM",
            "amount": 1041.15,
            "transaction_type": "debit",
            "currency": "INR",
            "balance": None,
        }]
        cleaned = clean_rows(rows)
        assert cleaned[0]["payment_method"] == "BBPS"


# ===========================================================================
# MERCHANT NORMALIZER TESTS
# ===========================================================================

class TestMerchantNormalizer:
    def test_blinkit(self):
        from src.cleaning.merchant_normalizer import normalize_merchant
        assert normalize_merchant("POS 9104 BLINKIT") == "Blinkit"

    def test_swiggy(self):
        from src.cleaning.merchant_normalizer import normalize_merchant
        assert normalize_merchant("UPI/824287/SWIGGY/ybl") == "Swiggy"

    def test_netflix(self):
        from src.cleaning.merchant_normalizer import normalize_merchant
        assert normalize_merchant("UPI/550316/NETFLIX") == "Netflix"

    def test_groww(self):
        from src.cleaning.merchant_normalizer import normalize_merchant
        assert normalize_merchant("GROWW SIP") == "Groww"

    def test_bescom(self):
        from src.cleaning.merchant_normalizer import normalize_merchant
        assert normalize_merchant("BBPS/ELECTRICITY/BESCOM") == "BESCOM"

    def test_dmart_via_phonepe(self):
        from src.cleaning.merchant_normalizer import normalize_merchant
        assert normalize_merchant("PHONEPE*DMART") == "DMart"

    def test_p2p_transfer_no_merchant(self):
        from src.cleaning.merchant_normalizer import normalize_merchant
        # UPI transfer to a person — no merchant
        assert normalize_merchant("UPI/709931/RAJESH KUMAR/paytm") is None

    def test_imps_p2p_no_merchant(self):
        from src.cleaning.merchant_normalizer import normalize_merchant
        assert normalize_merchant("IMPS/P2A/651206/Amit Verma") is None

    def test_unknown_description_returns_none(self):
        from src.cleaning.merchant_normalizer import normalize_merchant
        assert normalize_merchant("XYZABC_UNKNOWN_MERCHANT_123") is None

    def test_salary_detected(self):
        from src.cleaning.merchant_normalizer import normalize_merchant
        assert normalize_merchant("SALARY/EMPLOYER") == "Salary"

    def test_refund_detected(self):
        from src.cleaning.merchant_normalizer import normalize_merchant
        result = normalize_merchant("AMAZON REFUND")
        assert result is not None

    def test_case_insensitive(self):
        from src.cleaning.merchant_normalizer import normalize_merchant
        assert normalize_merchant("netflix") == "Netflix"
        assert normalize_merchant("NETFLIX") == "Netflix"

    def test_category_hint_for_subscriptions(self):
        from src.cleaning.merchant_normalizer import get_category_hint
        assert get_category_hint("SPOTIFY") == "Subscriptions"

    def test_category_hint_for_investments(self):
        from src.cleaning.merchant_normalizer import get_category_hint
        assert get_category_hint("GROWW SIP") == "Investments"


# ===========================================================================
# DEDUPLICATOR TESTS
# ===========================================================================

class TestDeduplicator:
    def test_fingerprint_deterministic(self):
        from src.cleaning.deduplicator import compute_fingerprint
        fp1 = compute_fingerprint("user_001", "bank_a.csv", "2025-10-01", "BLINKIT", 500.0)
        fp2 = compute_fingerprint("user_001", "bank_a.csv", "2025-10-01", "BLINKIT", 500.0)
        assert fp1 == fp2

    def test_fingerprint_different_users(self):
        from src.cleaning.deduplicator import compute_fingerprint
        fp1 = compute_fingerprint("user_001", "bank.csv", "2025-10-01", "BLINKIT", 500.0)
        fp2 = compute_fingerprint("user_002", "bank.csv", "2025-10-01", "BLINKIT", 500.0)
        assert fp1 != fp2

    def test_fingerprint_different_sources(self):
        from src.cleaning.deduplicator import compute_fingerprint
        fp1 = compute_fingerprint("user_001", "bank_a.csv", "2025-10-01", "BLINKIT", 500.0)
        fp2 = compute_fingerprint("user_001", "bank_b.csv", "2025-10-01", "BLINKIT", 500.0)
        assert fp1 != fp2

    def test_fingerprint_different_amounts(self):
        from src.cleaning.deduplicator import compute_fingerprint
        fp1 = compute_fingerprint("user_001", "bank.csv", "2025-10-01", "BLINKIT", 500.0)
        fp2 = compute_fingerprint("user_001", "bank.csv", "2025-10-01", "BLINKIT", 501.0)
        assert fp1 != fp2

    def test_add_fingerprints(self):
        from src.cleaning.deduplicator import add_fingerprints
        rows = [
            {"user_id": "u1", "transaction_date": "2025-10-01",
             "description_raw": "BLINKIT", "amount": 500.0},
        ]
        add_fingerprints(rows, "bank.csv")
        assert "source_fingerprint" in rows[0]
        assert len(rows[0]["source_fingerprint"]) == 64  # SHA-256 hex

    def test_mark_duplicates_intra_batch(self):
        from src.cleaning.deduplicator import compute_fingerprint, mark_duplicates
        fp = compute_fingerprint("u1", "f.csv", "2025-10-01", "X", 100.0)
        rows = [
            {"source_fingerprint": fp, "description_raw": "X"},
            {"source_fingerprint": fp, "description_raw": "X"},  # duplicate
        ]
        result = mark_duplicates(rows)
        assert len(result["unique"]) == 1
        assert len(result["intra_batch_dupes"]) == 1
        assert len(result["db_dupes"]) == 0

    def test_mark_duplicates_db_level(self):
        from src.cleaning.deduplicator import compute_fingerprint, mark_duplicates
        fp = compute_fingerprint("u1", "f.csv", "2025-10-01", "X", 100.0)
        rows = [{"source_fingerprint": fp, "description_raw": "X"}]
        result = mark_duplicates(rows, existing_fingerprints={fp})
        assert len(result["unique"]) == 0
        assert len(result["db_dupes"]) == 1

    def test_legitimate_different_transactions_not_deduplicated(self):
        """Same merchant, same amount, DIFFERENT dates → not duplicates."""
        from src.cleaning.deduplicator import compute_fingerprint, mark_duplicates
        fp1 = compute_fingerprint("u1", "f.csv", "2025-10-01", "NETFLIX", 649.0)
        fp2 = compute_fingerprint("u1", "f.csv", "2025-11-01", "NETFLIX", 649.0)
        rows = [
            {"source_fingerprint": fp1, "description_raw": "NETFLIX"},
            {"source_fingerprint": fp2, "description_raw": "NETFLIX"},
        ]
        result = mark_duplicates(rows)
        assert len(result["unique"]) == 2  # both are legitimate
        assert len(result["intra_batch_dupes"]) == 0


# ===========================================================================
# PIPELINE / INTEGRATION TESTS
# ===========================================================================

class TestPipeline:
    def test_import_bank_a(self, tmp_db, sample_dir):
        from src.ingestion.pipeline import ingest_file
        from src.utils.database import transaction_count
        conn, db_path = tmp_db
        result = ingest_file(
            source=sample_dir / "bank_a_user_001.csv",
            user_id="user_001",
            file_name="bank_a_user_001.csv",
            db_conn=conn,
            source_type="sample",
        )
        assert result.success, f"Import failed: {result.errors}"
        assert result.inserted_rows == 471
        assert result.invalid_rows == 0
        assert result.duplicate_rows == 0
        assert transaction_count(conn, "user_001") == 471

    def test_import_bank_b(self, tmp_db, sample_dir):
        from src.ingestion.pipeline import ingest_file
        from src.utils.database import transaction_count
        conn, db_path = tmp_db
        result = ingest_file(
            source=sample_dir / "bank_b_user_001.csv",
            user_id="user_002",
            file_name="bank_b_user_001.csv",
            db_conn=conn,
            source_type="sample",
        )
        assert result.success
        assert result.inserted_rows == 471
        assert transaction_count(conn, "user_002") == 471

    def test_import_bank_c(self, tmp_db, sample_dir):
        from src.ingestion.pipeline import ingest_file
        from src.utils.database import transaction_count
        conn, db_path = tmp_db
        result = ingest_file(
            source=sample_dir / "bank_c_user_001.csv",
            user_id="user_004",
            file_name="bank_c_user_001.csv",
            db_conn=conn,
            source_type="sample",
        )
        assert result.success, f"bank_c import failed: {result.errors}"
        assert result.inserted_rows > 0

    def test_import_synthetic_12_month(self, tmp_db, sample_dir):
        from src.ingestion.pipeline import ingest_file
        from src.utils.database import transaction_count
        conn, db_path = tmp_db
        result = ingest_file(
            source=sample_dir / "synthetic_12_month_statement.csv",
            user_id="user_003",
            file_name="synthetic_12_month_statement.csv",
            db_conn=conn,
            source_type="sample",
        )
        assert result.success
        assert result.inserted_rows == 2393
        assert transaction_count(conn, "user_003") == 2393

    def test_reimport_produces_zero_insertions(self, tmp_db, sample_dir):
        """Re-importing the same file should produce 0 new insertions."""
        from src.ingestion.pipeline import ingest_file
        from src.utils.database import transaction_count
        conn, db_path = tmp_db
        ingest_file(
            source=sample_dir / "bank_a_user_001.csv",
            user_id="user_001",
            file_name="bank_a_user_001.csv",
            db_conn=conn,
            source_type="sample",
        )
        count1 = transaction_count(conn, "user_001")
        result2 = ingest_file(
            source=sample_dir / "bank_a_user_001.csv",
            user_id="user_001",
            file_name="bank_a_user_001.csv",
            db_conn=conn,
            source_type="sample",
        )
        count2 = transaction_count(conn, "user_001")
        assert count1 == count2, "Re-import changed the count!"
        assert result2.inserted_rows == 0
        assert result2.duplicate_rows == 471

    def test_different_users_same_file_not_deduplicated(self, tmp_db, sample_dir):
        """Same file imported for two different users = two sets of transactions."""
        from src.ingestion.pipeline import ingest_file
        from src.utils.database import transaction_count
        conn, db_path = tmp_db
        ingest_file(
            source=sample_dir / "bank_a_user_001.csv",
            user_id="user_a",
            file_name="bank_a_user_001.csv",
            db_conn=conn,
            source_type="sample",
        )
        ingest_file(
            source=sample_dir / "bank_a_user_001.csv",
            user_id="user_b",
            file_name="bank_a_user_001.csv",
            db_conn=conn,
            source_type="sample",
        )
        assert transaction_count(conn, "user_a") == 471
        assert transaction_count(conn, "user_b") == 471

    def test_empty_csv_import_fails_gracefully(self, tmp_db, tmp_path):
        from src.ingestion.pipeline import ingest_file
        conn, db_path = tmp_db
        fpath = tmp_path / "empty.csv"
        fpath.write_bytes(b"")
        result = ingest_file(
            source=fpath, user_id="user_x", file_name="empty.csv", db_conn=conn
        )
        assert not result.success
        assert len(result.errors) > 0

    def test_unsupported_format_import_fails_gracefully(self, tmp_db, tmp_path):
        from src.ingestion.pipeline import ingest_file
        conn, db_path = tmp_db
        fpath = tmp_path / "data.pdf"
        fpath.write_bytes(b"%PDF-1.4 fake")
        result = ingest_file(
            source=fpath, user_id="user_x", file_name="data.pdf", db_conn=conn
        )
        assert not result.success

    def test_csv_with_missing_required_column(self, tmp_db):
        """CSV with no amount column should fail at mapping validation."""
        from src.ingestion.pipeline import ingest_file
        conn, db_path = tmp_db
        content = b"Date,Description,Balance\n2025-10-01,TEST,1000\n"
        result = ingest_file(
            source=content, user_id="user_x", file_name="no_amount.csv", db_conn=conn
        )
        assert not result.success

    def test_transactions_stored_with_correct_user_id(self, tmp_db, sample_dir):
        from src.ingestion.pipeline import ingest_file
        conn, db_path = tmp_db
        ingest_file(
            source=sample_dir / "bank_a_user_001.csv",
            user_id="user_001",
            file_name="bank_a_user_001.csv",
            db_conn=conn,
            source_type="sample",
        )
        rows = conn.execute(
            "SELECT DISTINCT user_id FROM transactions"
        ).fetchall()
        assert len(rows) == 1
        assert rows[0][0] == "user_001"

    def test_merchant_names_stored_in_db(self, tmp_db, sample_dir):
        from src.ingestion.pipeline import ingest_file
        conn, db_path = tmp_db
        ingest_file(
            source=sample_dir / "bank_a_user_001.csv",
            user_id="user_001",
            file_name="bank_a_user_001.csv",
            db_conn=conn,
            source_type="sample",
        )
        netflix_rows = conn.execute(
            "SELECT COUNT(*) FROM transactions WHERE merchant_name='Netflix' AND user_id='user_001'"
        ).fetchone()
        assert netflix_rows[0] > 0, "Netflix merchant not found in DB"

    def test_payment_method_stored_in_db(self, tmp_db, sample_dir):
        from src.ingestion.pipeline import ingest_file
        conn, db_path = tmp_db
        ingest_file(
            source=sample_dir / "bank_a_user_001.csv",
            user_id="user_001",
            file_name="bank_a_user_001.csv",
            db_conn=conn,
            source_type="sample",
        )
        upi_rows = conn.execute(
            "SELECT COUNT(*) FROM transactions WHERE payment_method='UPI' AND user_id='user_001'"
        ).fetchone()
        assert upi_rows[0] > 0, "No UPI transactions found"

    def test_all_three_sample_users_isolated(self, tmp_db, sample_dir):
        """bank_a, bank_b, synthetic each loaded for separate users."""
        from src.ingestion.pipeline import ingest_sample_dataset
        from src.utils.database import transaction_count
        conn, db_path = tmp_db
        results = ingest_sample_dataset(db_conn=conn, db_path=db_path)
        # All 3 succeed
        for r in results:
            assert r.success, f"Import failed: {r.source_file_name}: {r.errors}"
        # User isolation
        assert transaction_count(conn, "user_001") == 471
        assert transaction_count(conn, "user_002") == 471
        assert transaction_count(conn, "user_003") == 2393
        # Total = 3335
        assert transaction_count(conn) == 3335

    def test_description_raw_preserved(self, tmp_db):
        """Cleaning must never overwrite description_raw."""
        from src.ingestion.pipeline import ingest_file
        conn, db_path = tmp_db
        raw = "UPI/550316/NETFLIX"
        content = f"Date,Description,Debit,Credit,Balance\n2025-10-09,{raw},649,,17904\n".encode()
        ingest_file(source=content, user_id="u", file_name="t.csv", db_conn=conn)
        row = conn.execute(
            "SELECT description_raw FROM transactions WHERE user_id='u'"
        ).fetchone()
        assert row is not None
        assert row[0] == raw

    def test_xlsx_import(self, tmp_db):
        """Import a minimal XLSX and verify it stores correctly."""
        import openpyxl
        from src.ingestion.pipeline import ingest_file
        from src.utils.database import transaction_count
        conn, db_path = tmp_db
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["Date", "Description", "Debit", "Credit", "Balance"])
        ws.append(["2025-10-01", "BLINKIT", "500", "", "29500"])
        ws.append(["2025-10-02", "SALARY", "", "35000", "64500"])
        buf = io.BytesIO()
        wb.save(buf)
        result = ingest_file(
            source=buf.getvalue(), user_id="u_xlsx", file_name="test.xlsx",
            db_conn=conn, source_type="csv",
        )
        assert result.success, f"XLSX import failed: {result.errors}"
        assert transaction_count(conn, "u_xlsx") == 2
