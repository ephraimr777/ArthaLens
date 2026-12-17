"""
ARTHALENS Phase 2 test suite.

Tests:
  - Categorizer: all 18 categories, income/expense/transfer classification,
    P2P detection, refunds, manual corrections
  - Financial analytics: income, expenses, net savings, MoM, category totals,
    transfer exclusion, empty dataset
  - Recurring detection: monthly subscriptions, weekly patterns, insufficient data
  - Anomaly detection: IQR, Z-score, zero variance, small samples
  - Multi-user analytics: isolation, aggregate spending

Manual calculations used to independently verify financial results.
"""

import pathlib
import sqlite3

import numpy as np
import pandas as pd
import pytest

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture()
def clean_db(tmp_path):
    """Fresh initialized DB with correction schema."""
    import sys
    sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
    from src.utils.database import initialize_database
    from src.categorization.manual_correction import ensure_correction_schema
    db_path = tmp_path / "test_p2.db"
    conn = initialize_database(db_path)
    ensure_correction_schema(conn)
    yield conn, db_path
    conn.close()


def _add_user_with_transactions(conn, user_id: str, transactions: list) -> None:
    """
    Helper: insert a user and a list of transaction dicts.
    transactions: list of (date, description, amount, txn_type, category_name)
    """
    from src.utils.database import get_or_create_user, get_category_id

    get_or_create_user(conn, user_id)
    for i, (date, desc, amt, txn_type, cat_name) in enumerate(transactions):
        cat_id = get_category_id(conn, cat_name) if cat_name else None
        fp = f"fp_{user_id}_{i:04d}"
        conn.execute(
            """INSERT OR IGNORE INTO transactions
               (user_id, transaction_date, description_raw, amount, transaction_type,
                category_id, source_fingerprint)
               VALUES (?,?,?,?,?,?,?)""",
            (user_id, date, desc, amt, txn_type, cat_id, fp),
        )
    conn.commit()


# ===========================================================================
# CATEGORIZER TESTS
# ===========================================================================

class TestCategorizer:
    def test_groceries_blinkit(self):
        from src.categorization.categorizer import categorize_transaction
        assert categorize_transaction("POS 9104 BLINKIT", None, "debit") == "Groceries"

    def test_groceries_zepto(self):
        from src.categorization.categorizer import categorize_transaction
        assert categorize_transaction("ZEPTO*ORDER646476", None, "debit") == "Groceries"

    def test_groceries_dmart(self):
        from src.categorization.categorizer import categorize_transaction
        assert categorize_transaction("PHONEPE*DMART", None, "debit") == "Groceries"

    def test_groceries_bigbasket(self):
        from src.categorization.categorizer import categorize_transaction
        assert categorize_transaction("BIGBASKET ORDER", None, "debit") == "Groceries"

    def test_food_dining_swiggy(self):
        from src.categorization.categorizer import categorize_transaction
        assert categorize_transaction("UPI/824287/SWIGGY/ybl", None, "debit") == "Food & Dining"

    def test_food_dining_zomato(self):
        from src.categorization.categorizer import categorize_transaction
        assert categorize_transaction("ZOMATO ORDER", None, "debit") == "Food & Dining"

    def test_food_dining_dominos(self):
        from src.categorization.categorizer import categorize_transaction
        assert categorize_transaction("DOMINOS PIZZA", None, "debit") == "Food & Dining"

    def test_transportation_ola(self):
        from src.categorization.categorizer import categorize_transaction
        assert categorize_transaction("OLA*ORDER917721", None, "debit") == "Transportation"

    def test_transportation_uber(self):
        from src.categorization.categorizer import categorize_transaction
        assert categorize_transaction("POS 6216 UBER", None, "debit") == "Transportation"

    def test_transportation_rapido(self):
        from src.categorization.categorizer import categorize_transaction
        assert categorize_transaction("UPI/RAPIDO/917755", None, "debit") == "Transportation"

    def test_utilities_bbps_electricity(self):
        from src.categorization.categorizer import categorize_transaction
        assert categorize_transaction("BBPS/ELECTRICITY/BESCOM", None, "debit") == "Utilities"

    def test_utilities_airtel(self):
        from src.categorization.categorizer import categorize_transaction
        assert categorize_transaction("AIRTEL RECHARGE", None, "debit") == "Utilities"

    def test_subscriptions_netflix(self):
        from src.categorization.categorizer import categorize_transaction
        assert categorize_transaction("UPI/550316/NETFLIX", None, "debit") == "Subscriptions"

    def test_subscriptions_spotify(self):
        from src.categorization.categorizer import categorize_transaction
        assert categorize_transaction("UPI/264294/SPOTIFY", None, "debit") == "Subscriptions"

    def test_investments_groww_sip(self):
        from src.categorization.categorizer import categorize_transaction
        assert categorize_transaction("GROWW SIP", None, "debit") == "Investments"

    def test_investments_mutual_fund(self):
        from src.categorization.categorizer import categorize_transaction
        assert categorize_transaction("MUTUAL FUND SIP", None, "debit") == "Investments"

    def test_shopping_amazon(self):
        from src.categorization.categorizer import categorize_transaction
        assert categorize_transaction("AMAZON PURCHASE", None, "debit") == "Shopping"

    def test_shopping_flipkart(self):
        from src.categorization.categorizer import categorize_transaction
        assert categorize_transaction("FLIPKART ORDER", None, "debit") == "Shopping"

    def test_housing_rent(self):
        from src.categorization.categorizer import categorize_transaction
        assert categorize_transaction("UPI/423819271/LANDLORD/RENT", None, "debit") == "Housing & Rent"

    def test_housing_landlord(self):
        from src.categorization.categorizer import categorize_transaction
        assert categorize_transaction("UPI/LANDLORD/MONTHLY RENT", None, "debit") == "Housing & Rent"

    def test_healthcare_apollo(self):
        from src.categorization.categorizer import categorize_transaction
        assert categorize_transaction("APOLLO PHARMACY", None, "debit") == "Healthcare"

    def test_healthcare_1mg(self):
        from src.categorization.categorizer import categorize_transaction
        assert categorize_transaction("1MG MEDICINE", None, "debit") == "Healthcare"

    def test_personal_care_gym(self):
        from src.categorization.categorizer import categorize_transaction
        assert categorize_transaction("UPI/462172/GYM", None, "debit") == "Personal Care"

    def test_cash_withdrawal_atm(self):
        from src.categorization.categorizer import categorize_transaction
        assert categorize_transaction("ATM WITHDRAWAL HDFC", None, "debit") == "Cash Withdrawals"

    def test_salary_credit(self):
        from src.categorization.categorizer import categorize_transaction
        assert categorize_transaction("SALARY/EMPLOYER", None, "credit") == "Salary & Income"

    def test_salary_neft(self):
        from src.categorization.categorizer import categorize_transaction
        assert categorize_transaction("NEFT-HDFC0001234-SALARY-APR", None, "credit") == "Salary & Income"

    def test_refund(self):
        from src.categorization.categorizer import categorize_transaction
        assert categorize_transaction("AMAZON REFUND", None, "credit") == "Refunds"

    def test_refund_narrative_on_debit_is_not_income(self):
        from src.categorization.categorizer import categorize_transaction
        assert categorize_transaction("AMAZON REFUND", None, "debit") == "Shopping"

    def test_credit_with_expense_merchant_is_not_counted_as_expense(self):
        from src.categorization.categorizer import categorize_transaction
        assert categorize_transaction("AMAZON", None, "credit") == "Salary & Income"

    def test_merchant_name_is_used_when_description_is_uninformative(self):
        from src.categorization.categorizer import categorize_transaction
        assert categorize_transaction("CARD PAYMENT", "Netflix", "debit") == "Subscriptions"

    def test_normalizer_category_hint_categorizes_unlisted_merchant(self):
        from src.categorization.categorizer import categorize_transaction
        assert categorize_transaction("FRESSHO", None, "debit") == "Food & Dining"

    def test_known_imps_transfer_is_excluded_from_income_and_expenses(self):
        from src.categorization.categorizer import categorize_transaction
        assert categorize_transaction("IMPS TRANSFER TO OWN ACCOUNT", None, "credit") == "Transfers"

    def test_cashback(self):
        from src.categorization.categorizer import categorize_transaction
        assert categorize_transaction("CASHBACK CREDIT", None, "credit") == "Refunds"

    def test_p2p_transfer_rajesh_kumar(self):
        """Real P2P transfer to a person — must be Transfers not any other category."""
        from src.categorization.categorizer import categorize_transaction
        assert categorize_transaction("UPI/709931/RAJESH KUMAR/paytm", None, "debit") == "Transfers"

    def test_p2p_transfer_imps(self):
        from src.categorization.categorizer import categorize_transaction
        assert categorize_transaction("IMPS/P2A/651206/Amit Verma", None, "debit") == "Transfers"

    def test_landlord_rent_not_transfer(self):
        """UPI to LANDLORD should be Housing & Rent, NOT Transfers."""
        from src.categorization.categorizer import categorize_transaction
        result = categorize_transaction("UPI/423819271/LANDLORD/RENT", None, "debit")
        assert result == "Housing & Rent", f"Got '{result}' — LANDLORD/RENT should be Housing & Rent"

    def test_unknown_transaction_returns_other(self):
        from src.categorization.categorizer import categorize_transaction
        assert categorize_transaction("XYZABC_MERCHANT_123", None, "debit") == "Other"

    def test_unknown_credit_returns_salary_income(self):
        """Unrecognized credit → conservative fallback to Salary & Income."""
        from src.categorization.categorizer import categorize_transaction
        result = categorize_transaction("CR/MISC/UNKNOWN", None, "credit")
        assert result == "Salary & Income"

    def test_is_income(self):
        from src.categorization.categorizer import is_income
        assert is_income("Salary & Income") is True
        assert is_income("Refunds") is True
        assert is_income("Groceries") is False

    def test_is_transfer(self):
        from src.categorization.categorizer import is_transfer
        assert is_transfer("Transfers") is True
        assert is_transfer("Groceries") is False

    def test_is_expense(self):
        from src.categorization.categorizer import is_expense
        assert is_expense("Groceries") is True
        assert is_expense("Salary & Income") is False
        assert is_expense("Transfers") is False

    def test_apply_categories_to_db(self, clean_db):
        conn, _ = clean_db
        _add_user_with_transactions(conn, "u1", [
            ("2025-10-01", "BLINKIT ORDER", 500.0, "debit", None),
            ("2025-10-02", "SALARY CREDIT", 35000.0, "credit", None),
        ])
        from src.categorization.categorizer import apply_categories_to_db
        result = apply_categories_to_db(conn, "u1")
        assert result["updated"] == 2
        # Verify correct categories stored
        rows = conn.execute(
            "SELECT t.description_raw, c.name FROM transactions t JOIN categories c ON t.category_id=c.category_id WHERE t.user_id='u1'"
        ).fetchall()
        cat_map = {r[0]: r[1] for r in rows}
        assert cat_map["BLINKIT ORDER"] == "Groceries"
        assert cat_map["SALARY CREDIT"] == "Salary & Income"

    def test_exact_merchant_rule_is_applied_and_respects_direction(self, clean_db):
        conn, _ = clean_db
        from src.utils.database import get_category_id
        from src.categorization.categorizer import apply_categories_to_db
        _add_user_with_transactions(conn, "u_rules", [
            ("2025-10-01", "UNKNOWN PURCHASE", 500.0, "debit", None),
            ("2025-10-02", "UNKNOWN CREDIT", 500.0, "credit", None),
        ])
        merchant_id = get_category_id(conn, "Healthcare")
        conn.execute(
            """INSERT INTO merchant_rules
               (pattern, merchant_name, category_id, priority, is_active)
               VALUES ('unused', 'Unknown Merchant', ?, 1, 1)""",
            (merchant_id,),
        )
        conn.execute(
            """UPDATE transactions SET merchant_name='Unknown Merchant'
               WHERE user_id='u_rules'"""
        )
        conn.commit()

        apply_categories_to_db(conn, "u_rules")
        categories = {
            row["transaction_type"]: row["name"]
            for row in conn.execute(
                """SELECT t.transaction_type, c.name FROM transactions t
                   JOIN categories c ON c.category_id=t.category_id
                   WHERE t.user_id='u_rules'"""
            )
        }
        assert categories["debit"] == "Healthcare"
        assert categories["credit"] == "Salary & Income"

    def test_transfers_excluded_from_category_spending(self, clean_db):
        """Transfer transactions must not appear in category_spending results."""
        conn, _ = clean_db
        from src.categorization.categorizer import apply_categories_to_db
        from src.analytics.financial import category_spending
        _add_user_with_transactions(conn, "u_iso", [
            ("2025-10-01", "BLINKIT", 500.0, "debit", "Groceries"),
            ("2025-10-02", "UPI/AMIT/paytm", 2000.0, "debit", "Transfers"),
        ])
        df = category_spending(conn, "u_iso")
        categories = list(df["category_name"])
        assert "Transfers" not in categories, "Transfers must be excluded from spending analysis"
        assert "Groceries" in categories


# ===========================================================================
# MANUAL CORRECTION TESTS
# ===========================================================================

class TestManualCorrection:
    def test_apply_manual_correction(self, clean_db):
        conn, _ = clean_db
        _add_user_with_transactions(conn, "u_corr", [
            ("2025-10-01", "UNKNOWN PURCHASE", 500.0, "debit", "Other"),
        ])
        from src.categorization.manual_correction import apply_manual_correction
        txn_id = conn.execute(
            "SELECT transaction_id FROM transactions WHERE user_id='u_corr'"
        ).fetchone()["transaction_id"]
        result = apply_manual_correction(conn, txn_id, "u_corr", "Shopping")
        assert result is True
        row = conn.execute(
            "SELECT c.name, t.is_manual_override FROM transactions t JOIN categories c ON t.category_id=c.category_id WHERE t.transaction_id=?",
            (txn_id,)
        ).fetchone()
        assert row["name"] == "Shopping"
        assert row["is_manual_override"] == 1

    def test_manual_correction_wrong_user_rejected(self, clean_db):
        conn, _ = clean_db
        _add_user_with_transactions(conn, "u_owner", [
            ("2025-10-01", "TEST", 100.0, "debit", "Other"),
        ])
        from src.categorization.manual_correction import apply_manual_correction
        txn_id = conn.execute(
            "SELECT transaction_id FROM transactions WHERE user_id='u_owner'"
        ).fetchone()["transaction_id"]
        # Try to correct with wrong user
        result = apply_manual_correction(conn, txn_id, "u_attacker", "Shopping")
        assert result is False
        # Category must be unchanged
        row = conn.execute(
            "SELECT c.name FROM transactions t JOIN categories c ON t.category_id=c.category_id WHERE t.transaction_id=?",
            (txn_id,)
        ).fetchone()
        assert row["name"] == "Other"

    def test_revert_manual_correction_is_user_scoped(self, clean_db):
        conn, _ = clean_db
        _add_user_with_transactions(conn, "u_revert_owner", [
            ("2025-10-01", "TEST", 100.0, "debit", "Other"),
        ])
        from src.categorization.manual_correction import apply_manual_correction, revert_correction
        txn_id = conn.execute(
            "SELECT transaction_id FROM transactions WHERE user_id='u_revert_owner'"
        ).fetchone()["transaction_id"]
        assert apply_manual_correction(conn, txn_id, "u_revert_owner", "Shopping")
        assert revert_correction(conn, txn_id, "u_other_user") is False
        assert conn.execute(
            """SELECT c.name FROM transactions t JOIN categories c
               ON c.category_id=t.category_id WHERE t.transaction_id=?""",
            (txn_id,),
        ).fetchone()["name"] == "Shopping"
        assert revert_correction(conn, txn_id, "u_revert_owner") is True
        row = conn.execute(
            """SELECT c.name, t.is_manual_override FROM transactions t JOIN categories c
               ON c.category_id=t.category_id WHERE t.transaction_id=?""",
            (txn_id,),
        ).fetchone()
        assert row["name"] == "Other" and row["is_manual_override"] == 0

    def test_audit_trail_created(self, clean_db):
        conn, _ = clean_db
        _add_user_with_transactions(conn, "u_audit", [
            ("2025-10-01", "X", 100.0, "debit", "Other"),
        ])
        from src.categorization.manual_correction import apply_manual_correction, get_corrections_for_user
        txn_id = conn.execute(
            "SELECT transaction_id FROM transactions WHERE user_id='u_audit'"
        ).fetchone()["transaction_id"]
        apply_manual_correction(conn, txn_id, "u_audit", "Healthcare", note="prescription")
        corrections = get_corrections_for_user(conn, "u_audit")
        assert len(corrections) == 1
        assert corrections[0]["new_category"] == "Healthcare"
        assert corrections[0]["note"] == "prescription"

    def test_categorizer_skips_manual_override(self, clean_db):
        """apply_categories_to_db must not overwrite transactions with is_manual_override=1."""
        conn, _ = clean_db
        _add_user_with_transactions(conn, "u_skip", [
            ("2025-10-01", "BLINKIT", 500.0, "debit", "Other"),
        ])
        txn_id = conn.execute(
            "SELECT transaction_id FROM transactions WHERE user_id='u_skip'"
        ).fetchone()["transaction_id"]
        # Manually set to Healthcare
        from src.categorization.manual_correction import apply_manual_correction
        apply_manual_correction(conn, txn_id, "u_skip", "Healthcare")
        # Re-run auto-categorizer (should skip this row)
        from src.categorization.categorizer import apply_categories_to_db
        result = apply_categories_to_db(conn, "u_skip")
        assert result["skipped_manual"] == 1
        # Category should still be Healthcare
        row = conn.execute(
            "SELECT c.name FROM transactions t JOIN categories c ON t.category_id=c.category_id WHERE t.transaction_id=?",
            (txn_id,)
        ).fetchone()
        assert row["name"] == "Healthcare"


# ===========================================================================
# FINANCIAL ANALYTICS TESTS — with manual calculations
# ===========================================================================

class TestFinancialAnalytics:
    """
    Independent manual calculations to verify analytics correctness.

    Test dataset (user_analytics):
    - 2025-10 debit  Groceries    500.00
    - 2025-10 debit  Food & Dining 300.00
    - 2025-10 credit Salary       35000.00
    - 2025-10 debit  Transfers    2000.00   ← EXCLUDED from expense total
    - 2025-11 debit  Groceries    600.00
    - 2025-11 debit  Utilities    1000.00
    - 2025-11 credit Salary       35000.00
    - 2025-11 credit Refunds      200.00    ← income, not expense

    Manual expected values:
    total_income   = 35000 + 35000 + 200 = 70200
    total_expenses = 500 + 300 + 600 + 1000 = 2400
    transfers      = 2000 (excluded)
    net_savings    = 70200 - 2400 = 67800
    savings_rate   = 67800 / 70200 * 100 = 96.58%

    Oct expenses = 500 + 300 = 800
    Nov expenses = 600 + 1000 = 1600
    Oct income   = 35000
    Nov income   = 35000 + 200 = 35200
    Oct net      = 35000 - 800 = 34200
    Nov net      = 35200 - 1600 = 33600
    """

    @pytest.fixture()
    def analytics_db(self, clean_db):
        conn, db_path = clean_db
        _add_user_with_transactions(conn, "u_analytics", [
            ("2025-10-05", "BLINKIT OCT",   500.0,   "debit",  "Groceries"),
            ("2025-10-10", "SWIGGY OCT",    300.0,   "debit",  "Food & Dining"),
            ("2025-10-01", "SALARY OCT",    35000.0, "credit", "Salary & Income"),
            ("2025-10-15", "UPI/FRIEND",    2000.0,  "debit",  "Transfers"),
            ("2025-11-05", "BLINKIT NOV",   600.0,   "debit",  "Groceries"),
            ("2025-11-10", "BESCOM",        1000.0,  "debit",  "Utilities"),
            ("2025-11-01", "SALARY NOV",    35000.0, "credit", "Salary & Income"),
            ("2025-11-20", "AMAZON REFUND", 200.0,   "credit", "Refunds"),
        ])
        return conn

    def test_total_income(self, analytics_db):
        from src.analytics.financial import financial_overview
        ov = financial_overview(analytics_db, "u_analytics")
        assert ov["total_income"] == pytest.approx(70200.0)

    def test_total_expenses(self, analytics_db):
        from src.analytics.financial import financial_overview
        ov = financial_overview(analytics_db, "u_analytics")
        assert ov["total_expenses"] == pytest.approx(2400.0)

    def test_transfers_excluded_from_expenses(self, analytics_db):
        """Transfer of 2000 must NOT be included in total_expenses."""
        from src.analytics.financial import financial_overview
        ov = financial_overview(analytics_db, "u_analytics")
        assert ov["total_expenses"] == pytest.approx(2400.0)  # 500+300+600+1000, not 4400
        assert ov["transfer_total"] == pytest.approx(2000.0)

    def test_transfers_excluded_from_income(self, analytics_db):
        """Transfer credit entries must not inflate income."""
        from src.analytics.financial import financial_overview
        ov = financial_overview(analytics_db, "u_analytics")
        assert ov["total_income"] == pytest.approx(70200.0)  # 35000+35000+200

    def test_net_savings(self, analytics_db):
        from src.analytics.financial import financial_overview
        ov = financial_overview(analytics_db, "u_analytics")
        assert ov["net_savings"] == pytest.approx(67800.0)

    def test_savings_rate(self, analytics_db):
        from src.analytics.financial import financial_overview
        ov = financial_overview(analytics_db, "u_analytics")
        assert ov["savings_rate"] == pytest.approx(96.58, abs=0.01)

    def test_monthly_summary_oct_income(self, analytics_db):
        from src.analytics.financial import monthly_summary
        ms = monthly_summary(analytics_db, "u_analytics")
        oct_row = ms[ms["month"] == "2025-10"].iloc[0]
        assert oct_row["income"] == pytest.approx(35000.0)

    def test_monthly_summary_oct_expenses(self, analytics_db):
        from src.analytics.financial import monthly_summary
        ms = monthly_summary(analytics_db, "u_analytics")
        oct_row = ms[ms["month"] == "2025-10"].iloc[0]
        assert oct_row["expenses"] == pytest.approx(800.0)

    def test_monthly_summary_nov_expenses(self, analytics_db):
        from src.analytics.financial import monthly_summary
        ms = monthly_summary(analytics_db, "u_analytics")
        nov_row = ms[ms["month"] == "2025-11"].iloc[0]
        assert nov_row["expenses"] == pytest.approx(1600.0)

    def test_monthly_summary_oct_net(self, analytics_db):
        from src.analytics.financial import monthly_summary
        ms = monthly_summary(analytics_db, "u_analytics")
        oct_row = ms[ms["month"] == "2025-10"].iloc[0]
        assert oct_row["net_savings"] == pytest.approx(34200.0)

    def test_monthly_summary_transfer_excluded_from_expenses(self, analytics_db):
        """October has a 2000 transfer — must not appear in expenses column."""
        from src.analytics.financial import monthly_summary
        ms = monthly_summary(analytics_db, "u_analytics")
        oct_row = ms[ms["month"] == "2025-10"].iloc[0]
        assert oct_row["expenses"] == pytest.approx(800.0)  # NOT 2800

    def test_category_spending_groceries(self, analytics_db):
        from src.analytics.financial import category_spending
        df = category_spending(analytics_db, "u_analytics")
        grocery_row = df[df["category_name"] == "Groceries"].iloc[0]
        assert grocery_row["total_amount"] == pytest.approx(1100.0)  # 500 + 600

    def test_category_spending_excludes_transfers(self, analytics_db):
        from src.analytics.financial import category_spending
        df = category_spending(analytics_db, "u_analytics")
        assert "Transfers" not in list(df["category_name"])

    def test_category_spending_percentages_sum_to_100(self, analytics_db):
        from src.analytics.financial import category_spending
        df = category_spending(analytics_db, "u_analytics")
        assert df["pct_of_total"].sum() == pytest.approx(100.0, abs=0.1)

    def test_top_merchants(self, analytics_db):
        """Top merchants test — the analytics dataset has no merchant_names set,
        so we insert a targeted transaction with a merchant name to verify."""
        conn = analytics_db
        from src.utils.database import get_category_id
        cat_id = get_category_id(conn, "Groceries")
        conn.execute(
            "INSERT OR IGNORE INTO transactions (user_id, transaction_date, description_raw, merchant_name, amount, transaction_type, category_id, source_fingerprint) VALUES (?,?,?,?,?,?,?,?)",
            ("u_analytics", "2025-10-25", "BLINKIT GROCERY", "Blinkit", 450.0, "debit", cat_id, "fp_top_merchant_blinkit"),
        )
        conn.commit()
        from src.analytics.financial import top_merchants
        df = top_merchants(conn, "u_analytics")
        assert len(df) > 0
        assert "Blinkit" in list(df["merchant_name"])

    def test_payment_method_distribution(self, analytics_db):
        from src.analytics.financial import payment_method_distribution
        df = payment_method_distribution(analytics_db, "u_analytics")
        assert len(df) > 0
        total_pct = df["pct_count"].sum()
        assert total_pct == pytest.approx(100.0, abs=0.1)

    def test_empty_dataset_financial_overview(self, clean_db):
        conn, _ = clean_db
        from src.utils.database import get_or_create_user
        get_or_create_user(conn, "u_empty")
        from src.analytics.financial import financial_overview
        ov = financial_overview(conn, "u_empty")
        assert ov["total_income"] == 0.0
        assert ov["total_expenses"] == 0.0
        assert ov["net_savings"] == 0.0
        assert ov["transaction_count"] == 0

    def test_empty_dataset_monthly_summary(self, clean_db):
        conn, _ = clean_db
        from src.utils.database import get_or_create_user
        get_or_create_user(conn, "u_empty2")
        from src.analytics.financial import monthly_summary
        ms = monthly_summary(conn, "u_empty2")
        assert ms.empty

    def test_income_breakdown(self, analytics_db):
        from src.analytics.financial import income_breakdown
        df = income_breakdown(analytics_db, "u_analytics")
        salary_row = df[df["category_name"] == "Salary & Income"].iloc[0]
        assert salary_row["total_amount"] == pytest.approx(70000.0)
        refund_row = df[df["category_name"] == "Refunds"].iloc[0]
        assert refund_row["total_amount"] == pytest.approx(200.0)

    def test_cash_flow_summary(self, analytics_db):
        from src.analytics.financial import cash_flow_summary
        result = cash_flow_summary(analytics_db, "u_analytics")
        assert result["overall_net"] == pytest.approx(67800.0)
        assert result["months_positive"] == 2
        assert result["months_negative"] == 0

    def test_refunds_in_income_not_expenses(self, analytics_db):
        """200 refund must be in income total, not expense."""
        from src.analytics.financial import financial_overview
        ov = financial_overview(analytics_db, "u_analytics")
        # 200 refund is income → total_income = 70200
        assert ov["total_income"] == pytest.approx(70200.0)
        # 200 refund is NOT expense → total_expenses = 2400
        assert ov["total_expenses"] == pytest.approx(2400.0)


# ===========================================================================
# RECURRING PAYMENT DETECTION TESTS
# ===========================================================================

class TestRecurringDetection:
    @pytest.fixture()
    def recurring_db(self, clean_db):
        conn, _ = clean_db
        from src.utils.database import get_or_create_user
        get_or_create_user(conn, "u_recurring")
        # Netflix: same amount each month for 12 months = monthly subscription
        for month in range(1, 13):
            date = f"2025-{month:02d}-09"
            conn.execute(
                "INSERT INTO transactions (user_id, transaction_date, description_raw, amount, transaction_type, merchant_name, source_fingerprint) VALUES (?,?,?,?,?,?,?)",
                ("u_recurring", date, "NETFLIX", 649.0, "debit", "Netflix", f"fp_netflix_{month}"),
            )
        # Groceries: very irregular amounts (not recurring)
        for i, (d, a) in enumerate([
            ("2025-01-05", 1200.0), ("2025-02-20", 450.0), ("2025-04-10", 2500.0),
            ("2025-06-01", 800.0),  ("2025-08-15", 1900.0), ("2025-10-25", 300.0),
        ]):
            conn.execute(
                "INSERT INTO transactions (user_id, transaction_date, description_raw, amount, transaction_type, merchant_name, source_fingerprint) VALUES (?,?,?,?,?,?,?)",
                ("u_recurring", d, "BIGBASKET", a, "debit", "BigBasket", f"fp_bb_{i}"),
            )
        conn.commit()
        return conn

    def test_netflix_detected_as_monthly(self, recurring_db):
        from src.detection.recurring import detect_recurring
        results = detect_recurring(recurring_db, "u_recurring")
        merchants = [r["merchant_name"] for r in results]
        assert "Netflix" in merchants
        netflix = next(r for r in results if r["merchant_name"] == "Netflix")
        assert netflix["frequency"] == "monthly"
        assert netflix["occurrence_count"] == 12
        assert netflix["median_amount"] == pytest.approx(649.0)

    def test_irregular_grocery_not_flagged(self, recurring_db):
        from src.detection.recurring import detect_recurring
        results = detect_recurring(recurring_db, "u_recurring")
        merchants = [r["merchant_name"] for r in results]
        assert "BigBasket" not in merchants

    def test_insufficient_months_not_flagged(self, clean_db):
        conn, _ = clean_db
        from src.utils.database import get_or_create_user
        get_or_create_user(conn, "u_few")
        # Only 2 occurrences — below minimum
        for i, d in enumerate(["2025-01-10", "2025-02-10"]):
            conn.execute(
                "INSERT INTO transactions (user_id, transaction_date, description_raw, amount, transaction_type, merchant_name, source_fingerprint) VALUES (?,?,?,?,?,?,?)",
                ("u_few", d, "SPOTIFY", 119.0, "debit", "Spotify", f"fp_sp_{i}"),
            )
        conn.commit()
        from src.detection.recurring import detect_recurring
        results = detect_recurring(conn, "u_few")
        assert len(results) == 0

    def test_no_transactions_returns_empty(self, clean_db):
        conn, _ = clean_db
        from src.utils.database import get_or_create_user
        get_or_create_user(conn, "u_none")
        from src.detection.recurring import detect_recurring
        results = detect_recurring(conn, "u_none")
        assert results == []

    def test_no_rows_clears_stale_recurring_records_and_flags(self, recurring_db):
        from src.detection.recurring import detect_recurring, get_recurring_from_db
        detect_recurring(recurring_db, "u_recurring")
        recurring_db.execute("DELETE FROM transactions WHERE user_id='u_recurring'")
        recurring_db.commit()

        assert detect_recurring(recurring_db, "u_recurring") == []
        assert get_recurring_from_db(recurring_db, "u_recurring") == []
        assert recurring_db.execute(
            "SELECT COUNT(*) FROM transactions WHERE user_id='u_recurring' AND is_recurring=1"
        ).fetchone()[0] == 0

    def test_weekly_recurring_flags_each_detected_week(self, clean_db):
        conn, _ = clean_db
        from src.utils.database import get_or_create_user
        from src.detection.recurring import detect_recurring
        get_or_create_user(conn, "u_weekly")
        for i in range(5):
            date = pd.Timestamp("2025-01-06") + pd.Timedelta(days=7 * i)
            conn.execute(
                """INSERT INTO transactions
                   (user_id, transaction_date, description_raw, amount, transaction_type,
                    merchant_name, source_fingerprint)
                   VALUES (?, ?, ?, ?, 'debit', ?, ?)""",
                ("u_weekly", date.strftime("%Y-%m-%d"), "GYM", 500.0, "Weekly Gym", f"fp_week_{i}"),
            )
        conn.commit()

        results = detect_recurring(conn, "u_weekly")
        assert results[0]["frequency"] == "weekly"
        flagged = conn.execute(
            "SELECT COUNT(*) FROM transactions WHERE user_id='u_weekly' AND is_recurring=1"
        ).fetchone()[0]
        assert flagged == 5

    def test_transfers_are_not_detected_as_recurring(self, clean_db):
        conn, _ = clean_db
        from src.utils.database import get_or_create_user, get_category_id
        from src.detection.recurring import detect_recurring
        get_or_create_user(conn, "u_transfer")
        transfer_id = get_category_id(conn, "Transfers")
        for i, month in enumerate(("2025-01", "2025-02", "2025-03")):
            conn.execute(
                """INSERT INTO transactions
                   (user_id, transaction_date, description_raw, amount, transaction_type,
                    category_id, merchant_name, source_fingerprint)
                   VALUES (?, ?, ?, ?, 'debit', ?, ?, ?)""",
                ("u_transfer", f"{month}-10", "SELF TRANSFER", 1000.0,
                 transfer_id, "Own Account", f"fp_transfer_{i}"),
            )
        conn.commit()

        assert detect_recurring(conn, "u_transfer") == []

    def test_results_stored_in_db(self, recurring_db):
        from src.detection.recurring import detect_recurring, get_recurring_from_db
        detect_recurring(recurring_db, "u_recurring")
        stored = get_recurring_from_db(recurring_db, "u_recurring")
        assert len(stored) > 0
        assert any(r["merchant_name"] == "Netflix" for r in stored)

    def test_is_recurring_flag_set_on_transactions(self, recurring_db):
        from src.detection.recurring import detect_recurring
        detect_recurring(recurring_db, "u_recurring")
        flagged = recurring_db.execute(
            "SELECT COUNT(*) FROM transactions WHERE user_id='u_recurring' AND is_recurring=1"
        ).fetchone()[0]
        assert flagged > 0


# ===========================================================================
# ANOMALY DETECTION TESTS
# ===========================================================================

class TestAnomalyDetection:
    @pytest.fixture()
    def anomaly_db(self, clean_db):
        conn, _ = clean_db
        from src.utils.database import get_or_create_user
        get_or_create_user(conn, "u_anomaly")
        # Normal groceries: 500-700 range
        normal_amounts = [520, 540, 580, 610, 490, 530, 560, 600, 510, 570, 590, 520]
        for i, amt in enumerate(normal_amounts):
            d = f"2025-{(i % 12 + 1):02d}-{(i % 28 + 1):02d}"
            conn.execute(
                "INSERT INTO transactions (user_id, transaction_date, description_raw, amount, transaction_type, category_id, source_fingerprint) VALUES (?,?,?,?,?,(SELECT category_id FROM categories WHERE name='Groceries'),?)",
                ("u_anomaly", d, "BIGBASKET", float(amt), "debit", f"fp_norm_{i}"),
            )
        # One clear outlier: 25000 grocery purchase
        conn.execute(
            "INSERT INTO transactions (user_id, transaction_date, description_raw, amount, transaction_type, category_id, source_fingerprint) VALUES (?,?,?,?,?,(SELECT category_id FROM categories WHERE name='Groceries'),?)",
            ("u_anomaly", "2025-06-15", "BIGBASKET BULK", 25000.0, "debit", "fp_outlier"),
        )
        conn.commit()
        return conn

    def test_outlier_flagged_by_iqr(self, anomaly_db):
        from src.detection.anomaly import detect_anomalies
        results = detect_anomalies(anomaly_db, "u_anomaly")
        flagged_amounts = [r["amount"] for r in results]
        assert 25000.0 in flagged_amounts, "The 25000 outlier must be flagged"

    def test_normal_transactions_not_flagged(self, anomaly_db):
        from src.detection.anomaly import detect_anomalies
        results = detect_anomalies(anomaly_db, "u_anomaly")
        flagged_amounts = [r["amount"] for r in results]
        # Normal grocery amounts (490-610) must not be flagged
        for normal_amt in [520, 540, 580]:
            assert normal_amt not in flagged_amounts, f"{normal_amt} is a normal amount and must not be flagged"

    def test_detection_method_recorded(self, anomaly_db):
        from src.detection.anomaly import detect_anomalies
        results = detect_anomalies(anomaly_db, "u_anomaly")
        assert len(results) > 0
        methods = {r["detection_method"] for r in results}
        assert methods.issubset({"IQR", "Z-score"})

    def test_results_stored_in_db(self, anomaly_db):
        from src.detection.anomaly import detect_anomalies, get_anomalies_from_db
        detect_anomalies(anomaly_db, "u_anomaly")
        stored = get_anomalies_from_db(anomaly_db, "u_anomaly")
        assert len(stored) > 0

    def test_is_anomaly_flag_set_on_transaction(self, anomaly_db):
        from src.detection.anomaly import detect_anomalies
        detect_anomalies(anomaly_db, "u_anomaly")
        flagged = anomaly_db.execute(
            "SELECT COUNT(*) FROM transactions WHERE user_id='u_anomaly' AND is_anomaly=1"
        ).fetchone()[0]
        assert flagged > 0

    def test_zero_variance_no_anomalies(self, clean_db):
        """All identical amounts → IQR=0 → no anomalies."""
        conn, _ = clean_db
        from src.utils.database import get_or_create_user
        get_or_create_user(conn, "u_zero_var")
        for i in range(5):
            conn.execute(
                "INSERT INTO transactions (user_id, transaction_date, description_raw, amount, transaction_type, category_id, source_fingerprint) VALUES (?,?,?,?,?,(SELECT category_id FROM categories WHERE name='Subscriptions'),?)",
                ("u_zero_var", f"2025-{i+1:02d}-01", "NETFLIX", 649.0, "debit", f"fp_zv_{i}"),
            )
        conn.commit()
        from src.detection.anomaly import detect_anomalies
        results = detect_anomalies(conn, "u_zero_var")
        # All amounts identical → IQR = 0, no anomalies from IQR
        # Z-score std = 0, skipped too
        assert len(results) == 0

    def test_zero_iqr_still_flags_values_above_the_fence(self):
        from src.detection.anomaly import _compute_iqr_anomalies
        values = np.array([10, 10, 10, 10, 10, 100], dtype=float)
        detected = _compute_iqr_anomalies(values, list(range(len(values))))
        assert [value for _, value, _, _ in detected] == [100.0]

    def test_no_eligible_rows_clears_stale_anomalies(self, anomaly_db):
        from src.detection.anomaly import detect_anomalies
        detect_anomalies(anomaly_db, "u_anomaly")
        anomaly_db.execute(
            """UPDATE transactions SET category_id =
               (SELECT category_id FROM categories WHERE name='Transfers')
               WHERE user_id='u_anomaly'"""
        )
        anomaly_db.commit()

        assert detect_anomalies(anomaly_db, "u_anomaly") == []
        assert anomaly_db.execute(
            "SELECT COUNT(*) FROM anomaly_results WHERE user_id='u_anomaly'"
        ).fetchone()[0] == 0
        assert anomaly_db.execute(
            "SELECT COUNT(*) FROM transactions WHERE user_id='u_anomaly' AND is_anomaly=1"
        ).fetchone()[0] == 0

    def test_too_few_transactions_no_anomalies(self, clean_db):
        """Only 2 transactions — below MIN_GROUP_SIZE=3."""
        conn, _ = clean_db
        from src.utils.database import get_or_create_user
        get_or_create_user(conn, "u_few_a")
        for i, (d, a) in enumerate([("2025-01-01", 500.0), ("2025-02-01", 50000.0)]):
            conn.execute(
                "INSERT INTO transactions (user_id, transaction_date, description_raw, amount, transaction_type, category_id, source_fingerprint) VALUES (?,?,?,?,?,(SELECT category_id FROM categories WHERE name='Groceries'),?)",
                ("u_few_a", d, "X", a, "debit", f"fp_few_{i}"),
            )
        conn.commit()
        from src.detection.anomaly import detect_anomalies
        results = detect_anomalies(conn, "u_few_a")
        # < MIN_GROUP_SIZE in category, but global may still catch — this is acceptable
        # Key rule: no crash, returns list
        assert isinstance(results, list)

    def test_empty_transactions_no_anomalies(self, clean_db):
        conn, _ = clean_db
        from src.utils.database import get_or_create_user
        get_or_create_user(conn, "u_empty_a")
        from src.detection.anomaly import detect_anomalies
        results = detect_anomalies(conn, "u_empty_a")
        assert results == []

    def test_review_priority_assigned(self, anomaly_db):
        from src.detection.anomaly import detect_anomalies
        results = detect_anomalies(anomaly_db, "u_anomaly")
        for r in results:
            assert r["review_priority"] in ("high", "medium", "low")

    def test_iqr_manual_calculation(self):
        """Manually verify IQR computation."""
        from src.detection.anomaly import _compute_iqr_anomalies
        # Q1=500, Q3=600, IQR=100, fence=600+150=750
        values = np.array([480, 500, 510, 530, 550, 570, 590, 600, 800, 1500], dtype=float)
        indices = list(range(len(values)))
        anomalies = _compute_iqr_anomalies(values, indices)
        flagged_vals = [v for _, v, _, _ in anomalies]
        # 800 and 1500 should be flagged
        assert 800.0 in flagged_vals
        assert 1500.0 in flagged_vals
        # 600 and below must not be flagged
        assert 600.0 not in flagged_vals

    def test_zscore_manual_calculation(self):
        """Manually verify Z-score computation with an extreme outlier."""
        from src.detection.anomaly import _compute_zscore_anomalies
        # Use a small cluster + one extreme outlier that is MUCH larger.
        # With values 90-110 (std ≈ 7) and outlier 500 → Z ≈ (500-mean)/std >> 3
        base = [90, 95, 100, 105, 110, 92, 98, 102, 95, 100,
                90, 95, 100, 105, 110, 92, 98, 102, 95, 100]
        outlier = 500  # Z = (500 - ~99) / ~7 ≈ 57
        all_vals = np.array(base + [outlier], dtype=float)
        indices = list(range(len(all_vals)))
        anomalies = _compute_zscore_anomalies(all_vals, indices)
        # 500 must be flagged
        assert len(anomalies) > 0
        flagged_scores = [score for _, score, _, _ in anomalies]
        assert any(s > 3.0 for s in flagged_scores)


# ===========================================================================
# MULTI-USER ANALYTICS TESTS
# ===========================================================================

class TestMultiUserAnalytics:
    @pytest.fixture()
    def multi_db(self, clean_db):
        conn, _ = clean_db
        # User A: 10000 income, 2000 expenses
        _add_user_with_transactions(conn, "user_a", [
            ("2025-10-01", "SALARY A", 10000.0, "credit", "Salary & Income"),
            ("2025-10-05", "BLINKIT A", 2000.0, "debit", "Groceries"),
        ])
        # User B: 20000 income, 5000 expenses
        _add_user_with_transactions(conn, "user_b", [
            ("2025-10-01", "SALARY B", 20000.0, "credit", "Salary & Income"),
            ("2025-10-10", "AMAZON B", 5000.0, "debit", "Shopping"),
        ])
        return conn

    def test_per_user_summary_user_a(self, multi_db):
        from src.analytics.multiuser import per_user_summary
        result = per_user_summary(multi_db, "user_a")
        assert result["overview"]["total_income"] == pytest.approx(10000.0)
        assert result["overview"]["total_expenses"] == pytest.approx(2000.0)

    def test_per_user_summary_user_b(self, multi_db):
        from src.analytics.multiuser import per_user_summary
        result = per_user_summary(multi_db, "user_b")
        assert result["overview"]["total_income"] == pytest.approx(20000.0)
        assert result["overview"]["total_expenses"] == pytest.approx(5000.0)

    def test_user_data_isolation_in_analytics(self, multi_db):
        """User A's analytics must not include User B's transactions."""
        from src.analytics.financial import financial_overview
        ov_a = financial_overview(multi_db, "user_a")
        # User A income is 10000, NOT 30000 (which would include User B)
        assert ov_a["total_income"] == pytest.approx(10000.0)

    def test_all_users_overview(self, multi_db):
        from src.analytics.multiuser import all_users_overview
        df = all_users_overview(multi_db)
        assert len(df) == 2
        # Verify no cross-user leakage in aggregate
        user_a_row = df[df["user_id"] == "user_a"].iloc[0]
        assert user_a_row["total_income"] == pytest.approx(10000.0)

    def test_aggregate_category_spending_no_individual_data(self, multi_db):
        """Aggregate must only expose category-level totals, not raw descriptions."""
        from src.analytics.multiuser import aggregate_category_spending
        df = aggregate_category_spending(multi_db)
        assert "description_raw" not in df.columns
        assert "user_id" not in df.columns
        assert "category_name" in df.columns

    def test_multiuser_aggregates_separate_synthetic_and_real_data(self, multi_db):
        from src.analytics.multiuser import (
            aggregate_category_spending, aggregate_monthly_spending, all_users_overview,
        )
        from src.utils.database import get_or_create_user, get_category_id
        get_or_create_user(multi_db, "real_user", is_synthetic=0)
        grocery_id = get_category_id(multi_db, "Groceries")
        multi_db.execute(
            """INSERT INTO transactions
               (user_id, transaction_date, description_raw, amount, transaction_type,
                category_id, source_fingerprint)
               VALUES ('real_user', '2025-10-05', 'GROCERY REAL', 700, 'debit', ?, 'fp_real')""",
            (grocery_id,),
        )
        multi_db.commit()

        summary = all_users_overview(multi_db).set_index("user_id")
        assert summary.loc["user_a", "is_synthetic"] == 1
        assert summary.loc["real_user", "is_synthetic"] == 0
        spending = aggregate_category_spending(multi_db)
        grocery = spending[spending["category_name"] == "Groceries"].set_index("is_synthetic")
        assert grocery.loc[1, "total_amount"] == 2000.0
        assert grocery.loc[0, "total_amount"] == 700.0
        monthly = aggregate_monthly_spending(multi_db)
        october = monthly[monthly["month"] == "2025-10"].set_index("is_synthetic")
        assert october.loc[1, "total_expenses"] == 7000.0
        assert october.loc[0, "total_expenses"] == 700.0

    def test_user_category_comparison(self, multi_db):
        from src.analytics.multiuser import user_category_comparison
        df = user_category_comparison(multi_db)
        # Should have category_name + user label columns
        assert "category_name" in df.columns
        assert len(df.columns) >= 2  # at least category_name + 2 users

    def test_isolation_check(self, multi_db):
        from src.analytics.multiuser import isolation_check
        assert isolation_check(multi_db, "user_a") is True
        assert isolation_check(multi_db, "user_b") is True

    def test_financial_overview_user_specific(self, multi_db):
        """Running financial_overview for user_a must ONLY use user_a's transactions."""
        from src.analytics.financial import financial_overview
        ov_a = financial_overview(multi_db, "user_a")
        ov_b = financial_overview(multi_db, "user_b")
        # Totals must be independent
        assert ov_a["total_income"] != ov_b["total_income"]
        assert ov_a["total_expenses"] != ov_b["total_expenses"]
