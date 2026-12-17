"""
ARTHALENS — Recurring payment detection.

Algorithm (DEC-007 updated — two-tier approach):

A subscription/recurring payment appears as one transaction per billing period.
Some datasets have MULTIPLE transactions per merchant per month (e.g. multiple
Swiggy orders). The detector distinguishes subscription-style charges from
frequent-use merchants using monthly-bucket aggregation.

Tier 1 — Monthly-bucket detection (primary, for subscriptions/bills):
  1. For each merchant, extract distinct months (YYYY-MM) with transactions.
  2. If the merchant appears in >= 3 distinct months:
     a. Compute minimum amount per month (proxy for subscription price).
     b. Compute CV of those minimum monthly amounts.
     c. Flag as monthly recurring if CV <= 0.3 (consistent charge amount).
  Handles: Netflix, Spotify, Gym, Rent, Electricity, SIP, etc.

Tier 2 — Interval-based detection (secondary, for weekly patterns):
  Uses first-occurrence-per-week grouping to avoid multi-transaction distortion.
  Flags if median interval 7-10 days and CV <= 0.5.

Edge cases:
  - < 3 distinct months: skip.
  - All amounts identical (CV=0): flagged (perfectly consistent).
  - Large amount variance: not flagged.
  - Insufficient data: skip gracefully.
"""

import logging

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

MIN_MONTHS = 3           # Minimum distinct months to consider monthly recurring
MAX_AMOUNT_CV = 0.3      # Maximum coefficient of variation for monthly amounts
MIN_OCCURRENCES = 3      # Minimum occurrences for interval-based detection
MAX_INTERVAL_CV = 0.5    # Maximum CV for intervals (Tier 2)
WEEKLY_MIN = 7
WEEKLY_MAX = 10


def detect_recurring(conn, user_id: str) -> list:
    """
    Detect recurring payments for a user.
    Clears existing recurring_payments records for this user, then inserts fresh results.
    Returns list of dicts with detected recurring payments.
    """
    sql = """
        SELECT t.transaction_id, t.transaction_date, t.amount,
               t.merchant_name, t.description_raw,
               COALESCE(c.name, 'Other') AS category_name
        FROM transactions t
        LEFT JOIN categories c ON t.category_id = c.category_id
        WHERE t.user_id = ?
          AND t.transaction_type = 'debit'
          AND t.merchant_name IS NOT NULL
<<<<<<< HEAD
          AND COALESCE(c.category_type, 'other') IN ('expense', 'other')
=======
>>>>>>> origin/main
        ORDER BY t.merchant_name, t.transaction_date
    """
    rows = conn.execute(sql, (user_id,)).fetchall()
    if not rows:
<<<<<<< HEAD
        with conn:
            conn.execute("DELETE FROM recurring_payments WHERE user_id = ?", (user_id,))
            conn.execute("UPDATE transactions SET is_recurring = 0 WHERE user_id = ?", (user_id,))
=======
>>>>>>> origin/main
        return []

    df = pd.DataFrame(
        [dict(r) for r in rows],
        columns=["transaction_id", "transaction_date", "amount",
                 "merchant_name", "description_raw", "category_name"],
    )
    df["transaction_date"] = pd.to_datetime(df["transaction_date"])
    df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
    df["month"] = df["transaction_date"].dt.to_period("M").astype(str)

    detected = []
    seen_merchants = set()
<<<<<<< HEAD
    recurring_transaction_ids = {}
=======
>>>>>>> origin/main

    # ===========================================================
    # TIER 1: Monthly-bucket detection
    # ===========================================================
    for merchant, grp in df.groupby("merchant_name"):
        months = grp["month"].unique()
        n_months = len(months)

        if n_months < MIN_MONTHS:
            continue

        # Representative amount per month: use minimum (subscription price proxy)
        monthly_min_amounts = grp.groupby("month")["amount"].min().values.astype(float)

        if len(monthly_min_amounts) == 0:
            continue

        mean_amt = float(np.mean(monthly_min_amounts))
        if mean_amt == 0:
            continue

        cv_amt = float(np.std(monthly_min_amounts) / mean_amt)

        if cv_amt > MAX_AMOUNT_CV:
            continue

        # Passed Tier 1
        median_amount = float(np.median(monthly_min_amounts))
        last_date = str(grp["transaction_date"].max().date())
        first_date = str(grp["transaction_date"].min().date())
        total_occurrences = len(grp)

        note = (
            f"Appears in {n_months} distinct months from {first_date} to {last_date}. "
            f"Monthly amount CV={cv_amt:.3f} (consistent charges). "
            f"Total transactions: {total_occurrences}. Classified as monthly recurring."
        )

        detected.append({
            "user_id":               user_id,
            "merchant_name":         merchant,
            "median_amount":         round(median_amount, 2),
            "frequency":             "monthly",
            "median_interval_days":  30.0,
            "occurrence_count":      n_months,  # count of months, not raw transactions
            "last_date":             last_date,
            "detection_note":        note,
        })
        seen_merchants.add(merchant)
<<<<<<< HEAD
        representative_rows = grp.loc[grp.groupby("month")["amount"].idxmin()]
        recurring_transaction_ids[merchant] = representative_rows["transaction_id"].astype(int).tolist()
=======
>>>>>>> origin/main

    # ===========================================================
    # TIER 2: Weekly interval-based detection (skip already detected)
    # ===========================================================
    for merchant, grp in df.groupby("merchant_name"):
        if merchant in seen_merchants:
            continue
        if len(grp) < MIN_OCCURRENCES:
            continue

        # Use first transaction per week to avoid multi-transaction distortion
        grp = grp.copy()
        grp["week"] = grp["transaction_date"].dt.to_period("W")
<<<<<<< HEAD
        weekly_first = (
            grp.sort_values(["transaction_date", "transaction_id"])
            .groupby("week", as_index=False)
            .first()
        )
=======
        weekly_first = grp.groupby("week")["transaction_date"].min().reset_index()
        weekly_first = weekly_first.sort_values("transaction_date")
>>>>>>> origin/main

        if len(weekly_first) < MIN_OCCURRENCES:
            continue

        dates = weekly_first["transaction_date"]
        intervals = (dates - dates.shift(1)).dt.days.dropna().values.astype(float)

        if len(intervals) == 0:
            continue

        median_interval = float(np.median(intervals))
        mean_interval   = float(np.mean(intervals))

        if mean_interval == 0:
            continue

        cv_interval = float(np.std(intervals) / mean_interval)

        if cv_interval > MAX_INTERVAL_CV:
            continue
        if median_interval < WEEKLY_MIN or median_interval > WEEKLY_MAX:
            continue

        median_amount = float(grp["amount"].median())
        last_date = str(grp["transaction_date"].max().date())
        first_date = str(grp["transaction_date"].min().date())

        note = (
            f"Weekly pattern: {len(weekly_first)} week occurrences from {first_date} to {last_date}. "
            f"Median weekly interval: {median_interval:.0f} days (CV={cv_interval:.2f})."
        )

        detected.append({
            "user_id":               user_id,
            "merchant_name":         merchant,
            "median_amount":         round(median_amount, 2),
            "frequency":             "weekly",
            "median_interval_days":  round(median_interval, 1),
            "occurrence_count":      len(weekly_first),
            "last_date":             last_date,
            "detection_note":        note,
        })
        seen_merchants.add(merchant)
<<<<<<< HEAD
        recurring_transaction_ids[merchant] = weekly_first["transaction_id"].astype(int).tolist()
=======
>>>>>>> origin/main

    # --- Persist to DB ---
    # BUG-004 fix: is_recurring=1 should only be set on the subscription-tier
    # transaction for each billing period — not on every transaction from that
    # merchant.
    #
    # Problem with the original approach: a merchant like Domino's appears every
    # month (recurring by the Tier-1 monthly-bucket rule) but generates multiple
    # individual food orders per month with highly variable amounts.  Flagging ALL
    # of those orders as is_recurring=1 causes anomaly detection to skip them from
    # the global IQR pass, hiding genuinely unusual large orders.
    #
<<<<<<< HEAD
    # Monthly detections flag the minimum-amount transaction per month. Weekly
    # detections flag the first transaction in each detected week, matching the
    # representative occurrences used by the interval calculation.
=======
    # Correct approach: for each recurring merchant, identify the ONE transaction
    # per billing period that most represents the subscription charge (the minimum-
    # amount transaction per month — consistent with the subscription-price proxy
    # used in the detection algorithm).  Only those representative transactions
    # receive is_recurring=1.  This keeps the anomaly exclusion scoped to the
    # expected regular charge amount.
>>>>>>> origin/main
    #
    # Edge case: when occurrence_count == total_txns (one transaction per month,
    # e.g. Netflix, Rent, SIP), every transaction is the subscription charge —
    # behaviour is identical to the original.

    with conn:
        conn.execute("DELETE FROM recurring_payments WHERE user_id = ?", (user_id,))
        for rec in detected:
            conn.execute(
                """INSERT INTO recurring_payments
                   (user_id, merchant_name, median_amount, frequency,
                    median_interval_days, occurrence_count, last_date, detection_note)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    rec["user_id"], rec["merchant_name"], rec["median_amount"],
                    rec["frequency"], rec["median_interval_days"],
                    rec["occurrence_count"], rec["last_date"], rec["detection_note"],
                ),
            )

        # First clear all existing recurring flags for this user
        conn.execute(
            "UPDATE transactions SET is_recurring = 0 WHERE user_id = ?", (user_id,)
        )

<<<<<<< HEAD
        for rec in detected:
            for transaction_id in recurring_transaction_ids[rec["merchant_name"]]:
                conn.execute(
                    """UPDATE transactions SET is_recurring = 1
                       WHERE user_id = ? AND transaction_id = ?""",
                    (user_id, transaction_id),
                )
=======
        if detected:
            # For each recurring merchant, flag only the minimum-amount transaction
            # per calendar month (the subscription-charge proxy).  For pure-
            # subscription merchants (1 txn/month) this selects the only txn.
            for rec in detected:
                merchant = rec["merchant_name"]
                # Find the transaction_id of the minimum-amount txn in each month
                rows = conn.execute(
                    """SELECT transaction_id, amount,
                              strftime('%Y-%m', transaction_date) AS month
                       FROM transactions
                       WHERE user_id = ? AND merchant_name = ?
                         AND transaction_type = 'debit'
                       ORDER BY month, amount ASC""",
                    (user_id, merchant),
                ).fetchall()

                # Pick the lowest-amount txn per month (subscription proxy)
                seen_months: set = set()
                subscription_txn_ids = []
                for r in rows:
                    m = r[2]
                    if m not in seen_months:
                        seen_months.add(m)
                        subscription_txn_ids.append(r[0])

                if subscription_txn_ids:
                    placeholders = ",".join("?" * len(subscription_txn_ids))
                    conn.execute(
                        f"UPDATE transactions SET is_recurring = 1 "
                        f"WHERE transaction_id IN ({placeholders})",
                        subscription_txn_ids,
                    )
>>>>>>> origin/main

    logger.info("Recurring detection: user=%s found %d recurring merchants", user_id, len(detected))
    return detected


def get_recurring_from_db(conn, user_id: str) -> list:
    """Return stored recurring payment records for a user."""
    rows = conn.execute(
        "SELECT * FROM recurring_payments WHERE user_id = ? ORDER BY median_amount DESC",
        (user_id,),
    ).fetchall()
    return [dict(r) for r in rows]
