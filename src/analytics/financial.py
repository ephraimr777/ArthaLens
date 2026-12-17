"""
ARTHALENS — Financial analytics module.

All calculations operate on data already stored in the SQLite database
(after categorization). Results are returned as plain Python dicts/lists
so they can be used by both tests and the dashboard.

Key design rules
----------------
- Internal transfers (category_type='transfer') are EXCLUDED from all
  income and expense totals.
- Refunds (category_type='income') are included in total income but reported
  separately from salary/primary income.
- All amounts are in INR only.
- Calculations always filter by user_id — never mix users.
- Functions must work correctly with an empty dataset (return 0s, not errors).
- Month strings use format 'YYYY-MM' (e.g. '2025-10').

IMPORTANT: Functions here return raw numbers and dicts. No hardcoded expected
values. No fabricated results. Only what the database contains.
"""

import logging
from typing import Optional

import pandas as pd

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_transactions_df(conn, user_id: str) -> pd.DataFrame:
    """
    Load transactions for a user joined with their category info.
    Returns a DataFrame with:
      transaction_id, transaction_date, description_raw, merchant_name,
      amount, transaction_type, payment_method, category_name, category_type,
      is_manual_override, balance
    """
    sql = """
        SELECT t.transaction_id, t.transaction_date, t.description_raw,
               t.description_clean, t.merchant_name, t.amount,
               t.transaction_type, t.payment_method, t.balance,
               t.is_recurring, t.is_anomaly,
               COALESCE(c.name, 'Other') AS category_name,
               COALESCE(c.category_type, 'other') AS category_type
        FROM transactions t
        LEFT JOIN categories c ON t.category_id = c.category_id
        WHERE t.user_id = ?
        ORDER BY t.transaction_date
    """
    return pd.read_sql_query(sql, conn, params=(user_id,))


def _expense_mask(df: pd.DataFrame) -> pd.Series:
    """Boolean mask: rows that count as expenses (not transfers, not income)."""
    return df["category_type"].isin(["expense", "other"])


def _income_mask(df: pd.DataFrame) -> pd.Series:
    """Boolean mask: rows that count as income (salary, refunds, etc.)."""
    return df["category_type"] == "income"


def _transfer_mask(df: pd.DataFrame) -> pd.Series:
    """Boolean mask: rows that are internal transfers (excluded from totals)."""
    return df["category_type"] == "transfer"


# ---------------------------------------------------------------------------
# Financial Overview
# ---------------------------------------------------------------------------

def financial_overview(conn, user_id: str) -> dict:
    """
    Return a summary of key financial metrics for a user.

    {
      'total_income':       float,
      'total_expenses':     float,
      'net_savings':        float,
      'savings_rate':       float,  # 0-100%
      'transaction_count':  int,
      'transfer_count':     int,
      'transfer_total':     float,
      'date_range_start':   str,
      'date_range_end':     str,
      'currency':           'INR',
    }
    """
    df = _get_transactions_df(conn, user_id)

    if df.empty:
        return {
            "total_income": 0.0, "total_expenses": 0.0, "net_savings": 0.0,
            "savings_rate": 0.0, "transaction_count": 0, "transfer_count": 0,
            "transfer_total": 0.0, "date_range_start": None,
            "date_range_end": None, "currency": "INR",
        }

    income_mask = _income_mask(df)
    expense_mask = _expense_mask(df)
    transfer_mask = _transfer_mask(df)

    total_income   = float(df.loc[income_mask, "amount"].sum())
    total_expenses = float(df.loc[expense_mask, "amount"].sum())
    net_savings    = total_income - total_expenses
    savings_rate   = (net_savings / total_income * 100) if total_income > 0 else 0.0
    transfer_total = float(df.loc[transfer_mask, "amount"].sum())

    return {
        "total_income":      round(total_income, 2),
        "total_expenses":    round(total_expenses, 2),
        "net_savings":       round(net_savings, 2),
        "savings_rate":      round(savings_rate, 2),
        "transaction_count": len(df),
        "transfer_count":    int(transfer_mask.sum()),
        "transfer_total":    round(transfer_total, 2),
        "date_range_start":  df["transaction_date"].min(),
        "date_range_end":    df["transaction_date"].max(),
        "currency":          "INR",
    }


# ---------------------------------------------------------------------------
# Spending Analysis
# ---------------------------------------------------------------------------

def category_spending(conn, user_id: str) -> pd.DataFrame:
    """
    Return a DataFrame of expense totals by category.

    Columns: category_name, total_amount, transaction_count, pct_of_total
    Sorted by total_amount descending.
    Excludes transfers.
    """
    df = _get_transactions_df(conn, user_id)
    if df.empty:
        return pd.DataFrame(columns=["category_name", "total_amount", "transaction_count", "pct_of_total"])

    expense_df = df[_expense_mask(df)]
    if expense_df.empty:
        return pd.DataFrame(columns=["category_name", "total_amount", "transaction_count", "pct_of_total"])

    agg = expense_df.groupby("category_name").agg(
        total_amount=("amount", "sum"),
        transaction_count=("amount", "count"),
    ).reset_index()

    total = agg["total_amount"].sum()
    agg["pct_of_total"] = (agg["total_amount"] / total * 100).round(2) if total > 0 else 0.0
    agg["total_amount"] = agg["total_amount"].round(2)
    return agg.sort_values("total_amount", ascending=False).reset_index(drop=True)


def top_merchants(conn, user_id: str, n: int = 10) -> pd.DataFrame:
    """
    Return the top N merchants by total spending (expenses only).

    Columns: merchant_name, total_amount, transaction_count
    """
    df = _get_transactions_df(conn, user_id)
    if df.empty:
        return pd.DataFrame(columns=["merchant_name", "total_amount", "transaction_count"])

    expense_df = df[_expense_mask(df) & df["merchant_name"].notna()]
    if expense_df.empty:
        return pd.DataFrame(columns=["merchant_name", "total_amount", "transaction_count"])

    agg = expense_df.groupby("merchant_name").agg(
        total_amount=("amount", "sum"),
        transaction_count=("amount", "count"),
    ).reset_index()
    agg["total_amount"] = agg["total_amount"].round(2)
    return agg.sort_values("total_amount", ascending=False).head(n).reset_index(drop=True)


def payment_method_distribution(conn, user_id: str) -> pd.DataFrame:
    """
    Return transaction count and total amount by payment method.

    Columns: payment_method, transaction_count, total_amount, pct_count
    """
    df = _get_transactions_df(conn, user_id)
    if df.empty:
        return pd.DataFrame(columns=["payment_method", "transaction_count", "total_amount", "pct_count"])

    df["payment_method"] = df["payment_method"].fillna("Unknown")
    agg = df.groupby("payment_method").agg(
        transaction_count=("amount", "count"),
        total_amount=("amount", "sum"),
    ).reset_index()
    total_count = agg["transaction_count"].sum()
    agg["pct_count"] = (agg["transaction_count"] / total_count * 100).round(2) if total_count > 0 else 0.0
    agg["total_amount"] = agg["total_amount"].round(2)
    return agg.sort_values("transaction_count", ascending=False).reset_index(drop=True)


# ---------------------------------------------------------------------------
# Monthly Trends
# ---------------------------------------------------------------------------

def monthly_summary(conn, user_id: str) -> pd.DataFrame:
    """
    Return monthly income, expenses, net savings and transaction count.

    Columns: month (YYYY-MM), income, expenses, net_savings, tx_count, transfer_total
    Sorted by month ascending.
    """
    df = _get_transactions_df(conn, user_id)
    if df.empty:
        return pd.DataFrame(columns=["month", "income", "expenses", "net_savings", "tx_count", "transfer_total"])

    df["month"] = df["transaction_date"].str[:7]  # 'YYYY-MM'

    income_df  = df[_income_mask(df)].groupby("month")["amount"].sum().rename("income")
    expense_df = df[_expense_mask(df)].groupby("month")["amount"].sum().rename("expenses")
    transfer_df= df[_transfer_mask(df)].groupby("month")["amount"].sum().rename("transfer_total")
    tx_count   = df.groupby("month")["amount"].count().rename("tx_count")

    summary = pd.concat([income_df, expense_df, transfer_df, tx_count], axis=1).fillna(0)
    summary["net_savings"] = summary["income"] - summary["expenses"]
    summary = summary.reset_index().rename(columns={"index": "month"})
    # Ensure correct column order
    for col in ["income", "expenses", "net_savings", "transfer_total", "tx_count"]:
        summary[col] = summary[col].round(2)
    return summary.sort_values("month").reset_index(drop=True)


def month_over_month_change(conn, user_id: str) -> pd.DataFrame:
    """
    Return MoM expense change as a percentage for each month.

    Columns: month, expenses, prev_expenses, mom_change_pct
    """
    ms = monthly_summary(conn, user_id)
    if ms.empty or len(ms) < 2:
        return ms

    ms = ms.copy()
    ms["prev_expenses"] = ms["expenses"].shift(1)
    ms["mom_change_pct"] = (
        (ms["expenses"] - ms["prev_expenses"]) / ms["prev_expenses"] * 100
    ).round(2)
    return ms[["month", "expenses", "prev_expenses", "mom_change_pct"]].fillna(0)


def daily_spending(conn, user_id: str) -> pd.DataFrame:
    """
    Return daily expense totals.
    Columns: transaction_date, total_amount, tx_count
    """
    df = _get_transactions_df(conn, user_id)
    if df.empty:
        return pd.DataFrame(columns=["transaction_date", "total_amount", "tx_count"])

    expense_df = df[_expense_mask(df)]
    if expense_df.empty:
        return pd.DataFrame(columns=["transaction_date", "total_amount", "tx_count"])

    agg = expense_df.groupby("transaction_date").agg(
        total_amount=("amount", "sum"),
        tx_count=("amount", "count"),
    ).reset_index()
    agg["total_amount"] = agg["total_amount"].round(2)
    return agg.sort_values("transaction_date").reset_index(drop=True)


def average_monthly_spending(conn, user_id: str) -> float:
    """Return the average monthly expense total (excluding transfers)."""
    ms = monthly_summary(conn, user_id)
    if ms.empty:
        return 0.0
    return round(float(ms["expenses"].mean()), 2)


def income_breakdown(conn, user_id: str) -> pd.DataFrame:
    """
    Return income grouped by category (Salary & Income, Refunds, etc.).
    Columns: category_name, total_amount, transaction_count
    """
    df = _get_transactions_df(conn, user_id)
    if df.empty:
        return pd.DataFrame(columns=["category_name", "total_amount", "transaction_count"])

    income_df = df[_income_mask(df)]
    if income_df.empty:
        return pd.DataFrame(columns=["category_name", "total_amount", "transaction_count"])

    agg = income_df.groupby("category_name").agg(
        total_amount=("amount", "sum"),
        transaction_count=("amount", "count"),
    ).reset_index()
    agg["total_amount"] = agg["total_amount"].round(2)
    return agg.sort_values("total_amount", ascending=False).reset_index(drop=True)


def cash_flow_summary(conn, user_id: str) -> dict:
    """
    Cash-flow summary: net position per month and overall.
    Returns {'monthly': DataFrame, 'overall_net': float, 'months_positive': int, 'months_negative': int}
    """
    ms = monthly_summary(conn, user_id)
    if ms.empty:
        return {"monthly": ms, "overall_net": 0.0, "months_positive": 0, "months_negative": 0}

    return {
        "monthly":         ms,
        "overall_net":     round(float(ms["net_savings"].sum()), 2),
        "months_positive": int((ms["net_savings"] > 0).sum()),
        "months_negative": int((ms["net_savings"] < 0).sum()),
    }
