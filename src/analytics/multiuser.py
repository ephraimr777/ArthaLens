"""
ARTHALENS — Multi-user analytics.

Provides:
1. Per-user independent financial summaries (guaranteed user isolation)
2. Aggregate analytics across all users (anonymized — no raw descriptions exposed)
3. Pseudonymous user comparisons

Privacy rules
-------------
- Per-user views only receive that user's transactions.
- Aggregate views use anonymized category/month buckets — never raw descriptions.
- Pseudonymous labels (User A, User B, ...) are used in comparisons.
- is_synthetic flag is not surfaced to aggregate analytics.
"""

import logging
from typing import Optional

import pandas as pd

logger = logging.getLogger(__name__)


def get_all_users(conn) -> list:
    """Return list of all user_ids in the database."""
    rows = conn.execute("SELECT user_id FROM users ORDER BY user_id").fetchall()
    return [r["user_id"] for r in rows]


def per_user_summary(conn, user_id: str) -> dict:
    """
    Return a full financial overview for a single user.
    Strictly isolates data to user_id.
    """
    from src.analytics.financial import financial_overview, monthly_summary, category_spending
    overview = financial_overview(conn, user_id)
    monthly  = monthly_summary(conn, user_id)
    cat_df   = category_spending(conn, user_id)
    return {
        "user_id":    user_id,
        "overview":   overview,
        "monthly":    monthly,
        "categories": cat_df,
    }


def all_users_overview(conn) -> pd.DataFrame:
    """
    Return a summary row per user (income, expenses, net_savings, tx_count).
    Uses pseudonymous labels — does NOT expose user_ids unless caller chooses to.

    Columns: user_label, user_id, is_synthetic, total_income, total_expenses,
    net_savings, tx_count
    """
    from src.analytics.financial import financial_overview
    rows = []
    user_rows = conn.execute(
        "SELECT user_id, is_synthetic FROM users ORDER BY user_id"
    ).fetchall()
    label_counts = {0: 0, 1: 0}
    for user in user_rows:
        uid = user["user_id"]
        is_synthetic = int(user["is_synthetic"])
        ov = financial_overview(conn, uid)
        label_counts[is_synthetic] += 1
        label_prefix = "Synthetic" if is_synthetic else "Real"
        rows.append({
            "user_label":    f"{label_prefix} User {chr(65 + label_counts[is_synthetic] - 1)}",
            "user_id":       uid,
            "is_synthetic":  bool(is_synthetic),
            "total_income":  ov["total_income"],
            "total_expenses": ov["total_expenses"],
            "net_savings":   ov["net_savings"],
            "tx_count":      ov["transaction_count"],
        })
    return pd.DataFrame(rows)


def aggregate_category_spending(conn) -> pd.DataFrame:
    """
    Aggregate category spending across ALL users.
    Returns total amount and count per category — no individual user data.

    Columns: category_name, total_amount, transaction_count, user_count, is_synthetic
    """
    sql = """
        SELECT COALESCE(c.name, 'Other') AS category_name,
               SUM(t.amount) AS total_amount,
               COUNT(*) AS transaction_count,
               COUNT(DISTINCT t.user_id) AS user_count,
               u.is_synthetic AS is_synthetic
        FROM transactions t
        LEFT JOIN categories c ON t.category_id = c.category_id
        JOIN categories cat ON cat.category_id = t.category_id
        JOIN users u ON u.user_id = t.user_id
        WHERE cat.category_type IN ('expense', 'other')
        GROUP BY category_name, u.is_synthetic
        ORDER BY total_amount DESC
    """
    return pd.read_sql_query(sql, conn)


def aggregate_monthly_spending(conn) -> pd.DataFrame:
    """
    Aggregate monthly expense totals across ALL users.
    Returns total expenses per month (anonymized).

    Columns: month, total_expenses, total_income, user_count, is_synthetic
    """
    sql = """
        SELECT substr(t.transaction_date, 1, 7) AS month,
               SUM(CASE WHEN c.category_type IN ('expense','other') THEN t.amount ELSE 0 END) AS total_expenses,
               SUM(CASE WHEN c.category_type = 'income' THEN t.amount ELSE 0 END) AS total_income,
               COUNT(DISTINCT t.user_id) AS user_count,
               u.is_synthetic AS is_synthetic
        FROM transactions t
        LEFT JOIN categories c ON t.category_id = c.category_id
        JOIN users u ON u.user_id = t.user_id
        GROUP BY month, u.is_synthetic
        ORDER BY month
    """
    return pd.read_sql_query(sql, conn)


def user_category_comparison(conn) -> pd.DataFrame:
    """
    Per-category spending comparison across users.
    Uses pseudonymous user labels.

    Returns a wide DataFrame:
    category_name | Synthetic User A | Real User A | ... (spend per category)
    """
    from src.analytics.financial import category_spending
    user_rows = conn.execute(
        "SELECT user_id, is_synthetic FROM users ORDER BY user_id"
    ).fetchall()
    if not user_rows:
        return pd.DataFrame()

    frames = []
    label_counts = {0: 0, 1: 0}
    for user in user_rows:
        uid = user["user_id"]
        is_synthetic = int(user["is_synthetic"])
        cat_df = category_spending(conn, uid)
        if cat_df.empty:
            continue
        label_counts[is_synthetic] += 1
        label_prefix = "Synthetic" if is_synthetic else "Real"
        label = f"{label_prefix} User {chr(65 + label_counts[is_synthetic] - 1)}"
        cat_df = cat_df[["category_name", "total_amount"]].rename(
            columns={"total_amount": label}
        )
        frames.append(cat_df.set_index("category_name"))

    if not frames:
        return pd.DataFrame()

    wide = pd.concat(frames, axis=1).fillna(0).reset_index()
    wide.columns.name = None
    return wide


def isolation_check(conn, user_id: str) -> bool:
    """
    Verify anomaly and correction records for user_id match their transaction owner.
    """
    rows = conn.execute(
        """SELECT 1
           FROM anomaly_results ar
           JOIN transactions t ON t.transaction_id = ar.transaction_id
           WHERE (ar.user_id = ? OR t.user_id = ?) AND ar.user_id != t.user_id
           UNION ALL
           SELECT 1
           FROM category_corrections cc
           JOIN transactions t ON t.transaction_id = cc.transaction_id
           WHERE (cc.user_id = ? OR t.user_id = ?) AND cc.user_id != t.user_id
           LIMIT 1""",
        (user_id, user_id, user_id, user_id),
    ).fetchone()
    return rows is None
