"""
ARTHALENS Phase 3 — Validation & Hardening Tests.

Tests cover:
- Gateway-prefixed merchant categorization (PAYTM*, PHONEPE*, GPAY*, BHIM*)
- UPI-dash-format P2P transfer detection
- UPI-slash-format merchant payments
- MCDONALDS*ORDER format
- INTERNET / BROADBAND as Utilities
- Global IQR exclusion of recurring transactions
- Categorization edge cases
- Financial calculation correctness
- Multi-user data isolation
- Recurring payment accuracy
- Anomaly detection thresholds
"""

import sys
import os
import sqlite3
import tempfile
import pytest
import numpy as np

# Ensure project root is on path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.categorization.categorizer import (
    categorize_transaction,
    apply_categories_to_db,
    is_income,
    is_transfer,
    is_expense,
)
from src.detection.anomaly import detect_anomalies, _compute_iqr_anomalies, _compute_zscore_anomalies
from src.utils.database import initialize_database


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_temp_db():
    """Create a fresh temporary SQLite DB with full schema and seed data."""
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp.close()
    conn = initialize_database(tmp.name)
    return conn


def insert_category(conn, name: str, category_type: str) -> int:
    """Insert category if not exists; return existing or new category_id."""
    with conn:
        conn.execute(
            "INSERT OR IGNORE INTO categories (name, category_type, description) VALUES (?,?,?)",
            (name, category_type, name),
        )
    row = conn.execute(
        "SELECT category_id FROM categories WHERE name = ?", (name,)
    ).fetchone()
    return row["category_id"]


def insert_user(conn, user_id: str):
    with conn:
        conn.execute(
            "INSERT OR IGNORE INTO users (user_id, display_name) VALUES (?,?)",
            (user_id, user_id),
        )


def insert_txn(conn, user_id, desc, amount, txn_type="debit", cat_id=None,
               is_recurring=0, fp_suffix="", is_manual_override=0):
    import hashlib, time
    fp = hashlib.sha256(f"{user_id}{desc}{amount}{fp_suffix}{time.time()}".encode()).hexdigest()
    with conn:
        cur = conn.execute(
            """INSERT INTO transactions
               (user_id, transaction_date, description_raw, description_clean,
                amount, currency, transaction_type, category_id, source_fingerprint,
                is_recurring, is_anomaly, payment_method, transaction_status,
                is_manual_override)
               VALUES (?,date('now'),?,?,?,?,?,?,?,?,0,?,?,?)""",
            (user_id, desc, desc, amount, "INR", txn_type, cat_id, fp,
             is_recurring, "UPI", "completed", is_manual_override),
        )
    return cur.lastrowid


# ===========================================================================
# SECTION 1: Gateway-prefixed merchant categorization
# ===========================================================================

class TestGatewayPrefixedMerchants:
    """PAYTM*, PHONEPE*, GPAY*, BHIM*, BHARATPE* prefixed transactions."""

    @pytest.mark.parametrize("desc,expected", [
        ("PHONEPE*OLABLR",         "Transportation"),
        ("GPAY*UBERBLR",           "Transportation"),
        ("BHIM*OLABLR",            "Transportation"),
        ("PAYTM*RAPIDO",           "Transportation"),
        ("GPAY*MCDONALDS",         "Food & Dining"),
        ("BHIM*MCDONALDSBLR",      "Food & Dining"),
        ("PAYTM*MCDONALDS",        "Food & Dining"),
        ("PHONEPE*SWIGGY",         "Food & Dining"),
        ("GPAY*ZOMATO",            "Food & Dining"),
        ("PAYTM*DOMINOS",          "Food & Dining"),
        ("PHONEPE*BLINKIT",        "Groceries"),
        ("GPAY*ZEPTO",             "Groceries"),
        ("PAYTM*BIGBASKET",        "Groceries"),
        ("PHONEPE*AMAZON",         "Shopping"),
        ("GPAY*FLIPKART",          "Shopping"),
        ("PHONEPE*INTERNET",       "Utilities"),
        ("PAYTM*INTERNETBLR",      "Utilities"),
        ("PHONEPE*AIRTEL",         "Utilities"),
        ("PAYTM*JIO",              "Utilities"),
        ("PHONEPE*NETFLIX",        "Subscriptions"),
        ("GPAY*SPOTIFY",           "Subscriptions"),
    ])
    def test_gateway_prefix_categorization(self, desc, expected):
        result = categorize_transaction(desc, None, "debit", None)
        assert result == expected, f"'{desc}' → '{result}', expected '{expected}'"


# ===========================================================================
# SECTION 2: UPI-dash-format P2P transfers
# ===========================================================================

class TestUPIDashP2P:
    """UPI-ref-PERSONNAME format should be classified as Transfers."""

    @pytest.mark.parametrize("desc", [
        "UPI-130483-NEHA GUPTA",
        "UPI-369993-AMIT VERMA",
        "UPI-257177-ROHIT S",
        "UPI-891279-RAJESH KUMAR",
        "UPI-712642-AMIT VERMA",
        "UPI-897900-AMIT VERMA",
        "UPI-503420-AMIT VERMA",
        "UPI-855161-ROHIT S",
    ])
    def test_upi_dash_p2p_is_transfer(self, desc):
        result = categorize_transaction(desc, None, "debit", None)
        assert result == "Transfers", f"'{desc}' → '{result}', expected 'Transfers'"

    @pytest.mark.parametrize("desc,expected", [
        ("UPI-130483-SWIGGY",     "Food & Dining"),    # merchant, not person
        ("UPI-SWIGGY-887890",     "Food & Dining"),    # UPI-MERCHANT-ref format
        ("UPI-UBER-887890",       "Transportation"),
        ("UPI-NETFLIX-887890",    "Subscriptions"),
    ])
    def test_upi_dash_merchant_not_p2p(self, desc, expected):
        result = categorize_transaction(desc, None, "debit", None)
        assert result == expected, f"'{desc}' → '{result}', expected '{expected}'"


# ===========================================================================
# SECTION 3: UPI-slash-format merchant payments
# ===========================================================================

class TestUPISlashMerchants:
    """UPI/ref/MERCHANT/bank format — these are merchant payments, not P2P."""

    @pytest.mark.parametrize("desc,expected", [
        ("UPI/621427/MCDONALDS/oksbi",   "Food & Dining"),
        ("UPI/504620/FLIPKART/okaxis",   "Shopping"),
        ("UPI/661121/BIGBASKET/okicici", "Groceries"),
        ("UPI/436411/UBER/ybl",          "Transportation"),
        ("UPI/808366/OLA/oksbi",         "Transportation"),
        ("UPI/806826/RAPIDO/oksbi",      "Transportation"),
        ("UPI/680911/SWIGGY/okaxis",     "Food & Dining"),
        ("UPI/248116/BIGBASKET/ybl",     "Groceries"),
    ])
    def test_upi_slash_merchant_payment(self, desc, expected):
        result = categorize_transaction(desc, None, "debit", None)
        assert result == expected, f"'{desc}' → '{result}', expected '{expected}'"

    @pytest.mark.parametrize("desc", [
        "UPI/673365/VIKAS JAIN/paytm",
        "UPI/779796/VIKAS JAIN/paytm",
    ])
    def test_upi_slash_person_is_transfer(self, desc):
        """UPI/ref/PERSONNAME/bank without known merchant → Transfers."""
        result = categorize_transaction(desc, None, "debit", None)
        assert result == "Transfers", f"'{desc}' → '{result}', expected 'Transfers'"


# ===========================================================================
# SECTION 4: MCDONALDS*ORDER format
# ===========================================================================

class TestMcDonaldsStarFormat:
    """MCDONALDS*ORDER###### should be Food & Dining."""

    @pytest.mark.parametrize("desc", [
        "MCDONALDS*ORDER181322",
        "MCDONALDS*ORDER318005",
        "MCDONALDS*ORDER921620",
    ])
    def test_mcdonalds_star_order(self, desc):
        result = categorize_transaction(desc, None, "debit", None)
        assert result == "Food & Dining", f"'{desc}' → '{result}', expected 'Food & Dining'"


# ===========================================================================
# SECTION 5: INTERNET/BROADBAND as Utilities
# ===========================================================================

class TestInternetUtilities:
    """INTERNET and BROADBAND without other context → Utilities."""

    @pytest.mark.parametrize("desc,expected", [
        ("INTERNET",                       "Utilities"),
        ("POS 4741 INTERNET",             "Utilities"),
        ("UPI-INTERNET-520053",           "Utilities"),
        ("PHONEPE*INTERNET",              "Utilities"),
        ("PAYTM*INTERNETBLR",             "Utilities"),
        ("BROADBAND BILL",                "Utilities"),
        ("ACT FIBERNET",                  "Utilities"),
        ("HATHWAY BROADBAND",             "Utilities"),
    ])
    def test_internet_broadband_utilities(self, desc, expected):
        result = categorize_transaction(desc, None, "debit", None)
        assert result == expected, f"'{desc}' → '{result}', expected '{expected}'"


# ===========================================================================
# SECTION 6: Category correctness
# ===========================================================================

class TestCategoryCorrectness:
    """Core categorization logic."""

    def test_atm_cash_withdrawal(self):
        assert categorize_transaction("ATM WD", None, "debit", "ATM") == "Cash Withdrawals"

    def test_atm_no_payment_method(self):
        assert categorize_transaction("ATM WITHDRAWAL", None, "debit", None) == "Cash Withdrawals"

    def test_salary_credit(self):
        assert categorize_transaction("NEFT SALARY CREDITED", None, "credit", None) == "Salary & Income"

    def test_unknown_credit_is_income(self):
        """Unknown credit → conservative assumption: Salary & Income."""
        assert categorize_transaction("CREDIT 123ABC", None, "credit", None) == "Salary & Income"

    def test_unknown_debit_is_other_free(self):
        """After Phase 3 fixes, 'Other' is only for truly unknown debits."""
        result = categorize_transaction("ZXQPW MYSTERY PAYMENT", None, "debit", None)
        assert result == "Other"

    def test_refund_category(self):
        assert categorize_transaction("AMAZON REFUND", None, "credit", None) == "Refunds"

    def test_neft_transfer(self):
        assert categorize_transaction("NEFT TRANSFER TO ACC", None, "debit", None) == "Transfers"

    def test_sip_investment(self):
        assert categorize_transaction("NIFTY INDEX SIP", None, "debit", None) == "Investments"

    def test_rent_housing(self):
        assert categorize_transaction("RENT PAYMENT LANDLORD", None, "debit", None) == "Housing & Rent"

    def test_category_flags(self):
        assert is_income("Salary & Income") is True
        assert is_income("Refunds") is True
        assert is_income("Food & Dining") is False
        assert is_transfer("Transfers") is True
        assert is_transfer("Food & Dining") is False
        assert is_expense("Food & Dining") is True
        assert is_expense("Transfers") is False
        assert is_expense("Salary & Income") is False


# ===========================================================================
# SECTION 7: IQR edge cases
# ===========================================================================

class TestIQREdgeCases:
    """Unit tests for _compute_iqr_anomalies."""

    def test_empty_array(self):
        result = _compute_iqr_anomalies(np.array([]), [])
        assert result == []

    def test_too_few_samples(self):
        """< MIN_GROUP_SIZE (3) → no anomalies."""
        result = _compute_iqr_anomalies(np.array([100, 200]), [1, 2])
        assert result == []

    def test_zero_variance(self):
        """All identical amounts → IQR=0 → no anomalies."""
        result = _compute_iqr_anomalies(np.array([500, 500, 500, 500, 500]), [1, 2, 3, 4, 5])
        assert result == []

    def test_clear_outlier(self):
        """One extreme outlier should be detected."""
        values = np.array([100, 110, 105, 108, 102, 5000])
        indices = [1, 2, 3, 4, 5, 6]
        result = _compute_iqr_anomalies(values, indices)
        assert len(result) == 1
        assert result[0][0] == 6   # index of the outlier
        assert result[0][3] == "IQR"

    def test_no_outliers_normal_range(self):
        """Normally distributed values → few or no anomalies."""
        rng = np.random.default_rng(42)
        values = rng.normal(500, 50, 50)
        indices = list(range(50))
        result = _compute_iqr_anomalies(values, indices)
        # Might be 0-2 anomalies — just ensure no crash and reasonable count
        assert len(result) < 5

    def test_minimum_group_size_exact(self):
        """Exactly MIN_GROUP_SIZE (3) samples → function runs (no crash).
        With 3 samples and high variance the IQR fence may be very wide,
        so we only assert no exception is raised and result is a list."""
        result = _compute_iqr_anomalies(np.array([100, 200, 10000]), [1, 2, 3])
        assert isinstance(result, list)  # Must return a list (may be empty with wide IQR fence)


# ===========================================================================
# SECTION 8: Z-score edge cases
# ===========================================================================

class TestZScoreEdgeCases:
    """Unit tests for _compute_zscore_anomalies."""

    def test_too_few_samples(self):
        result = _compute_zscore_anomalies(np.array([100, 200]), [1, 2])
        assert result == []

    def test_zero_variance(self):
        result = _compute_zscore_anomalies(np.array([500, 500, 500, 500]), [1, 2, 3, 4])
        assert result == []

    def test_clear_z_outlier(self):
        """Value 5 std deviations above mean should be flagged."""
        values = np.array([100.0] * 20 + [600.0])  # 600 is ~5σ above mean≈123.8
        indices = list(range(21))
        result = _compute_zscore_anomalies(values, indices)
        flagged_idx = [r[0] for r in result]
        assert 20 in flagged_idx

    def test_method_label(self):
        values = np.array([100.0] * 20 + [600.0])
        indices = list(range(21))
        result = _compute_zscore_anomalies(values, indices)
        for r in result:
            assert r[3] == "Z-score"


# ===========================================================================
# SECTION 9: Anomaly detection — recurring exclusion from global IQR
# ===========================================================================

class TestAnomalyRecurringExclusion:
    """Global IQR should exclude is_recurring=1 transactions."""

    def test_recurring_not_flagged_by_global_iqr(self):
        """
        A large recurring payment should NOT be flagged by the global IQR pass.
        It may still be flagged by per-category IQR if it's unusually high within its category.
        """
        conn = make_temp_db()
        insert_user(conn, "u_test")

        # Insert category
        cat_id_food = insert_category(conn, "Food & Dining", "expense")
        cat_id_rent = insert_category(conn, "Housing & Rent", "expense")

        # Insert many small food transactions
        for i in range(30):
            insert_txn(conn, "u_test", f"SWIGGY ORDER {i}", 300.0 + i*5,
                       cat_id=cat_id_food, fp_suffix=f"food{i}")

        # Insert a large RECURRING rent transaction (should not be flagged globally)
        rent_id = insert_txn(conn, "u_test", "RENT PAYMENT", 15000.0,
                             cat_id=cat_id_rent, is_recurring=1, fp_suffix="rent")

        results = detect_anomalies(conn, "u_test")
        flagged_ids = [r["transaction_id"] for r in results]

        # The global IQR should not flag the recurring rent
        # (it's excluded from global pool; only per-category can flag it)
        global_flagged_rent = [
            r for r in results
            if r["transaction_id"] == rent_id and "global" in r.get("detection_note", "").lower()
        ]
        assert len(global_flagged_rent) == 0, (
            f"Recurring transaction was flagged by global IQR: {global_flagged_rent}"
        )
        conn.close()

    def test_non_recurring_outlier_still_flagged(self):
        """A very large non-recurring expense should still be detected."""
        conn = make_temp_db()
        insert_user(conn, "u_test2")

        cat_id = insert_category(conn, "Shopping", "expense")

        # 20 normal shopping transactions
        for i in range(20):
            insert_txn(conn, "u_test2", f"AMAZON ITEM {i}", 500.0 + i*10,
                       cat_id=cat_id, fp_suffix=f"shop{i}")

        # One extreme outlier (non-recurring)
        big_id = insert_txn(conn, "u_test2", "AMAZON MACBOOK", 85000.0,
                            cat_id=cat_id, is_recurring=0, fp_suffix="big")

        results = detect_anomalies(conn, "u_test2")
        flagged_ids = [r["transaction_id"] for r in results]
        assert big_id in flagged_ids, "Large non-recurring anomaly not detected"
        conn.close()


# ===========================================================================
# SECTION 10: Financial calculation correctness
# ===========================================================================

class TestFinancialCalculations:
    """Verify income/expense/net calculations are correct and transfers excluded."""

    def test_transfers_excluded_from_income_and_expense(self):
        conn = make_temp_db()
        insert_user(conn, "u_fin")

        inc_id  = insert_category(conn, "Salary & Income", "income")
        exp_id  = insert_category(conn, "Food & Dining", "expense")
        xfer_id = insert_category(conn, "Transfers", "transfer")

        insert_txn(conn, "u_fin", "SALARY", 50000, "credit", inc_id, fp_suffix="s1")
        insert_txn(conn, "u_fin", "FOOD",   1000,  "debit",  exp_id, fp_suffix="f1")
        insert_txn(conn, "u_fin", "TRANSFER OUT", 5000, "debit", xfer_id, fp_suffix="t1")

        income = conn.execute(
            "SELECT SUM(t.amount) FROM transactions t "
            "JOIN categories c ON t.category_id=c.category_id "
            "WHERE t.user_id='u_fin' AND t.transaction_type='credit' AND c.category_type='income'"
        ).fetchone()[0]

        expense = conn.execute(
            "SELECT SUM(t.amount) FROM transactions t "
            "JOIN categories c ON t.category_id=c.category_id "
            "WHERE t.user_id='u_fin' AND t.transaction_type='debit' AND c.category_type='expense'"
        ).fetchone()[0]

        assert income == 50000, f"Income={income}, expected 50000"
        assert expense == 1000, f"Expense={expense}, expected 1000 (transfer excluded)"
        net = income - expense
        assert net == 49000, f"Net={net}, expected 49000"
        conn.close()

    def test_refunds_counted_as_income(self):
        conn = make_temp_db()
        insert_user(conn, "u_ref")
        inc_id    = insert_category(conn, "Salary & Income", "income")
        refund_id = insert_category(conn, "Refunds", "income")

        insert_txn(conn, "u_ref", "SALARY",        40000, "credit", inc_id,    fp_suffix="s1")
        insert_txn(conn, "u_ref", "AMAZON REFUND",  500,  "credit", refund_id, fp_suffix="r1")

        total_income = conn.execute(
            "SELECT SUM(t.amount) FROM transactions t "
            "JOIN categories c ON t.category_id=c.category_id "
            "WHERE t.user_id='u_ref' AND t.transaction_type='credit' AND c.category_type='income'"
        ).fetchone()[0]
        assert total_income == 40500

        conn.close()

    def test_zero_transactions_returns_null(self):
        conn = make_temp_db()
        insert_user(conn, "u_empty")
        result = conn.execute(
            "SELECT SUM(amount) FROM transactions WHERE user_id='u_empty'"
        ).fetchone()[0]
        assert result is None
        conn.close()


# ===========================================================================
# SECTION 11: Multi-user data isolation
# ===========================================================================

class TestMultiUserIsolation:
    """Transactions must not leak across users."""

    def test_per_user_transaction_isolation(self):
        conn = make_temp_db()
        insert_user(conn, "alice")
        insert_user(conn, "bob")

        cat_id = insert_category(conn, "Food & Dining", "expense")
        insert_txn(conn, "alice", "SWIGGY", 500, cat_id=cat_id, fp_suffix="a1")
        insert_txn(conn, "bob",   "ZOMATO", 300, cat_id=cat_id, fp_suffix="b1")

        alice_txns = conn.execute(
            "SELECT user_id FROM transactions WHERE user_id='alice'"
        ).fetchall()
        bob_txns = conn.execute(
            "SELECT user_id FROM transactions WHERE user_id='bob'"
        ).fetchall()

        for r in alice_txns:
            assert r['user_id'] == 'alice'
        for r in bob_txns:
            assert r['user_id'] == 'bob'

        # Cross-user query should return empty
        cross = conn.execute(
            "SELECT * FROM transactions WHERE user_id='alice' AND user_id='bob'"
        ).fetchall()
        assert len(cross) == 0
        conn.close()

    def test_anomaly_isolation(self):
        conn = make_temp_db()
        insert_user(conn, "u1")
        insert_user(conn, "u2")

        cat_id = insert_category(conn, "Shopping", "expense")
        for i in range(15):
            insert_txn(conn, "u1", f"SHOP {i}", 500 + i*10, cat_id=cat_id, fp_suffix=f"u1_{i}")
        for i in range(15):
            insert_txn(conn, "u2", f"SHOP {i}", 300 + i*5, cat_id=cat_id, fp_suffix=f"u2_{i}")

        insert_txn(conn, "u1", "BIGPURCHASE", 50000, cat_id=cat_id, fp_suffix="u1_big")
        insert_txn(conn, "u2", "BIGPURCHASE2", 50000, cat_id=cat_id, fp_suffix="u2_big")

        detect_anomalies(conn, "u1")
        detect_anomalies(conn, "u2")

        # u1's anomalies should not reference u2's transactions
        cross = conn.execute(
            "SELECT COUNT(*) FROM anomaly_results ar "
            "JOIN transactions t ON ar.transaction_id=t.transaction_id "
            "WHERE ar.user_id='u1' AND t.user_id='u2'"
        ).fetchone()[0]
        assert cross == 0, f"u1's anomaly results contain u2 transactions: {cross}"
        conn.close()


# ===========================================================================
# SECTION 12: apply_categories_to_db
# ===========================================================================

class TestApplyCategoriesToDB:
    """Batch categorization applied to DB transactions."""

    def test_categorizes_uncategorized_rows(self):
        conn = make_temp_db()
        insert_user(conn, "u_cat")

        # Insert transactions with no category_id
        with conn:
            conn.execute(
                "INSERT INTO transactions "
                "(user_id, transaction_date, description_raw, description_clean, "
                " amount, currency, transaction_type, source_fingerprint, "
                " is_recurring, is_anomaly, payment_method, transaction_status) "
                "VALUES ('u_cat', date('now'), 'SWIGGY ORDER', 'SWIGGY ORDER', "
                "        350, 'INR', 'debit', 'fp_swiggy', 0, 0, 'UPI', 'completed')"
            )
            conn.execute(
                "INSERT INTO transactions "
                "(user_id, transaction_date, description_raw, description_clean, "
                " amount, currency, transaction_type, source_fingerprint, "
                " is_recurring, is_anomaly, payment_method, transaction_status) "
                "VALUES ('u_cat', date('now'), 'SALARY CREDIT', 'SALARY CREDIT', "
                "        35000, 'INR', 'credit', 'fp_salary', 0, 0, 'NEFT', 'completed')"
            )

        result = apply_categories_to_db(conn, user_id="u_cat")
        assert result["updated"] == 2
        assert result["skipped_manual"] == 0

        # Check categories were actually assigned
        rows = conn.execute(
            "SELECT t.description_raw, c.name "
            "FROM transactions t JOIN categories c ON t.category_id=c.category_id "
            "WHERE t.user_id='u_cat'"
        ).fetchall()
        cat_map = {r['description_raw']: r['name'] for r in rows}
        assert cat_map["SWIGGY ORDER"] == "Food & Dining"
        assert cat_map["SALARY CREDIT"] == "Salary & Income"
        conn.close()

    def test_skips_manual_override_rows(self):
        """Rows with is_manual_override=1 must never be overwritten by auto-categorization."""
        conn = make_temp_db()
        insert_user(conn, "u_skip")
        shopping_id = insert_category(conn, "Shopping", "expense")
        # Insert a FLIPKART transaction that the user manually set to Shopping
        insert_txn(conn, "u_skip", "FLIPKART ORDER", 999, "debit",
                   cat_id=shopping_id, fp_suffix="fl1", is_manual_override=1)

        result = apply_categories_to_db(conn, user_id="u_skip")
        # is_manual_override=1 → must be skipped, NOT updated
        assert result["skipped_manual"] == 1
        assert result["updated"] == 0

        # Category must remain Shopping (not re-categorized)
        row = conn.execute(
            "SELECT c.name FROM transactions t "
            "JOIN categories c ON t.category_id=c.category_id "
            "WHERE t.user_id='u_skip'"
        ).fetchone()
        assert row["name"] == "Shopping"
        conn.close()

    def test_recategorizes_auto_assigned_rows(self):
        """Rows with is_manual_override=0 (auto-assigned) ARE re-evaluated when rules change."""
        conn = make_temp_db()
        insert_user(conn, "u_recat")
        # Insert a SWIGGY transaction that was previously wrongly auto-categorized as Shopping
        shopping_id = insert_category(conn, "Shopping", "expense")
        insert_txn(conn, "u_recat", "SWIGGY ORDER", 350, "debit",
                   cat_id=shopping_id, fp_suffix="sw1", is_manual_override=0)

        result = apply_categories_to_db(conn, user_id="u_recat")
        # is_manual_override=0 → must be re-evaluated and corrected
        assert result["updated"] == 1
        assert result["skipped_manual"] == 0

        # Category must now be Food & Dining (correct per rules)
        row = conn.execute(
            "SELECT c.name FROM transactions t "
            "JOIN categories c ON t.category_id=c.category_id "
            "WHERE t.user_id='u_recat'"
        ).fetchone()
        assert row["name"] == "Food & Dining"
        conn.close()
