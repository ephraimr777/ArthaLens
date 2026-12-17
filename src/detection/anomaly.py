"""
ARTHALENS — Anomaly detection module.

Methods
-------
IQR (primary):
  - Compute Q1, Q3, IQR = Q3 - Q1 for a group of transactions.
  - Flag transactions where amount > Q3 + 1.5 * IQR.
  - Only flags unusually HIGH expenses (not unusually low — which are not anomalous).
  - Per-category grouping when category has ≥ 10 transactions.
  - Falls back to global user-level detection when per-category sample is too small.

Z-score (secondary):
  - Compute mean and std for a group.
  - Flag transactions where Z > 3.0.
  - Requires std > 0 (skips zero-variance groups).

Edge cases handled:
  - < 3 transactions in a group: skip — insufficient data.
  - Zero variance (all amounts identical): IQR=0 → no anomalies; Z-score skipped.
  - Missing amounts: excluded from group statistics but not flagged.
  - Negative amounts: excluded (should not appear after validation).
  - Single outlier distorting stats: IQR is robust to this by design.

Output:
  - Stores results in anomaly_results table.
  - Updates is_anomaly flag on transaction rows.
  - Returns list of dicts for immediate use.

An anomaly is an UNUSUAL transaction requiring review — not proof of fraud.
"""

import logging
from typing import Optional

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

MIN_GROUP_SIZE = 3     # Minimum transactions in a group to compute statistics
Z_THRESHOLD    = 3.0   # Standard deviations for Z-score flag
IQR_MULTIPLIER = 1.5   # Standard IQR fence multiplier


def _compute_iqr_anomalies(values: np.ndarray, indices: list) -> list:
    """
    Given an array of amounts and their corresponding row indices,
    return list of (index, score, threshold, method) for anomalies detected by IQR.
    score = amount value. threshold = Q3 + 1.5*IQR.
    """
    if len(values) < MIN_GROUP_SIZE:
        return []

    q1  = np.percentile(values, 25)
    q3  = np.percentile(values, 75)
    iqr = q3 - q1

<<<<<<< HEAD
=======
    if iqr == 0:
        # Zero-variance group: no anomalies detectable by IQR
        return []

>>>>>>> origin/main
    upper_fence = q3 + IQR_MULTIPLIER * iqr
    anomalies = []
    for idx, val in zip(indices, values):
        if val > upper_fence:
            anomalies.append((idx, float(val), float(upper_fence), "IQR"))
    return anomalies


def _compute_zscore_anomalies(values: np.ndarray, indices: list) -> list:
    """
    Return list of (index, zscore, threshold, method) for Z-score anomalies.
    Only flags positive outliers (Z > threshold).
    """
    if len(values) < MIN_GROUP_SIZE:
        return []

    std = float(np.std(values))
    if std == 0:
        return []

    mean = float(np.mean(values))
    anomalies = []
    for idx, val in zip(indices, values):
        z = (val - mean) / std
        if z >= Z_THRESHOLD:
            anomalies.append((idx, float(z), Z_THRESHOLD, "Z-score"))
    return anomalies


def detect_anomalies(conn, user_id: str) -> list:
    """
    Detect anomalous transactions for a user.

    Strategy:
    1. Per-category IQR (primary): detects outliers within each spending category.
    2. Per-category Z-score (secondary): additional statistical check per category.
    3. Global IQR pass: catches cross-category outliers — BUT recurring payments are
       EXCLUDED from the global pass to prevent flagging regular rent/SIP/subscription
       payments that are large but expected.

    Key improvement over naive global IQR:
    - Recurring transactions (is_recurring=1) are excluded from the global IQR pool.
    - This prevents systematic false positives from large-but-regular payments.
    - Per-category IQR still runs on all transactions (recurring can be unusual within
      their own category if an amount spikes).

    Clears existing anomaly_results for the user, inserts fresh results,
    and updates is_anomaly on transaction rows.

    Returns list of anomaly dicts.
    """
    sql = """
        SELECT t.transaction_id, t.transaction_date, t.description_raw,
               t.merchant_name, t.amount, t.is_recurring,
               COALESCE(c.name, 'Other') AS category_name,
               c.category_type
        FROM transactions t
        LEFT JOIN categories c ON t.category_id = c.category_id
        WHERE t.user_id = ?
          AND t.transaction_type = 'debit'
          AND t.amount > 0
          AND COALESCE(c.category_type, 'other') IN ('expense', 'other')
        ORDER BY t.transaction_date
    """
    rows = conn.execute(sql, (user_id,)).fetchall()
    if not rows:
<<<<<<< HEAD
        with conn:
            conn.execute("DELETE FROM anomaly_results WHERE user_id = ?", (user_id,))
            conn.execute("UPDATE transactions SET is_anomaly = 0 WHERE user_id = ?", (user_id,))
=======
>>>>>>> origin/main
        return []

    df = pd.DataFrame([dict(r) for r in rows])
    df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
    df = df.dropna(subset=["amount"])

    # Store detected anomalies: txn_id → {'method', 'score', 'threshold', 'note'}
    # Use a dict to avoid double-flagging the same transaction
    anomaly_map = {}

    # --- Per-category IQR pass ---
    for cat, grp in df.groupby("category_name"):
        vals    = grp["amount"].values
        indices = grp["transaction_id"].values
        for idx, score, threshold, method in _compute_iqr_anomalies(vals, indices):
            if idx not in anomaly_map:
                note = (
                    f"Amount {score:.2f} exceeds IQR upper fence of {threshold:.2f} "
                    f"within category '{cat}' (n={len(vals)})."
                )
                anomaly_map[idx] = {
                    "method": method, "score": score, "threshold": threshold,
                    "note": note, "group": f"category:{cat}",
                }

    # --- Per-category Z-score pass ---
    for cat, grp in df.groupby("category_name"):
        vals    = grp["amount"].values
        indices = grp["transaction_id"].values
        for idx, z, threshold, method in _compute_zscore_anomalies(vals, indices):
            if idx not in anomaly_map:
                note = (
                    f"Z-score {z:.2f} exceeds threshold {threshold} "
                    f"within category '{cat}' (n={len(vals)})."
                )
                anomaly_map[idx] = {
                    "method": method, "score": z, "threshold": threshold,
                    "note": note, "group": f"category:{cat}",
                }

    # --- Global IQR pass — EXCLUDING recurring transactions ---
    # Recurring payments (rent, SIP, subscriptions) are large-but-expected.
    # Including them in global IQR would inflate Q3 or pull up the fence unfairly.
    # We exclude is_recurring=1 transactions from the GLOBAL pool only.
    non_recurring_df = df[df["is_recurring"] == 0]
    global_vals    = non_recurring_df["amount"].values
    global_indices = non_recurring_df["transaction_id"].values
    for idx, score, threshold, method in _compute_iqr_anomalies(global_vals, global_indices):
        if idx not in anomaly_map:
            note = (
                f"Amount {score:.2f} exceeds global IQR upper fence of {threshold:.2f} "
                f"(all expense transactions, n={len(global_vals)})."
            )
            anomaly_map[idx] = {
                "method": method, "score": score, "threshold": threshold,
                "note": note, "group": "global",
            }

    if not anomaly_map:
        # Clear old results
        with conn:
            conn.execute("DELETE FROM anomaly_results WHERE user_id = ?", (user_id,))
            conn.execute("UPDATE transactions SET is_anomaly = 0 WHERE user_id = ?", (user_id,))
        return []

    # --- Determine review priority ---
    # Compute global 99th percentile for high/medium split
    p99 = float(np.percentile(df["amount"].values, 99)) if len(df) >= MIN_GROUP_SIZE else float("inf")
    p95 = float(np.percentile(df["amount"].values, 95)) if len(df) >= MIN_GROUP_SIZE else float("inf")

    # Build result list joined with transaction metadata
    txn_lookup = df.set_index("transaction_id").to_dict("index")
    results = []
    for txn_id, anom in anomaly_map.items():
        txn = txn_lookup.get(txn_id, {})
        amt = txn.get("amount", 0)
        priority = "high" if amt >= p99 else ("medium" if amt >= p95 else "low")
        results.append({
            "transaction_id":  int(txn_id),
            "user_id":         user_id,
            "transaction_date": txn.get("transaction_date"),
            "description_raw": txn.get("description_raw"),
            "merchant_name":   txn.get("merchant_name"),
            "amount":          float(amt),
            "category_name":   txn.get("category_name"),
            "detection_method": anom["method"],
            "score":           anom["score"],
            "threshold_used":  anom["threshold"],
            "review_priority": priority,
            "detection_note":  anom["note"],
        })

    # Sort by amount descending
    results.sort(key=lambda x: x["amount"], reverse=True)

    # --- Persist to DB ---
    with conn:
        conn.execute("DELETE FROM anomaly_results WHERE user_id = ?", (user_id,))
        conn.execute("UPDATE transactions SET is_anomaly = 0 WHERE user_id = ?", (user_id,))

        for r in results:
            conn.execute(
                """INSERT INTO anomaly_results
                   (transaction_id, user_id, detection_method, score,
                    threshold_used, review_priority, detection_note)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    r["transaction_id"], r["user_id"], r["detection_method"],
                    r["score"], r["threshold_used"], r["review_priority"],
                    r["detection_note"],
                ),
            )
        # Flag transactions
        txn_ids = [r["transaction_id"] for r in results]
        if txn_ids:
            placeholders = ",".join("?" * len(txn_ids))
            conn.execute(
                f"UPDATE transactions SET is_anomaly = 1 WHERE transaction_id IN ({placeholders})",
                txn_ids,
            )

    logger.info(
        "Anomaly detection: user=%s found %d anomalies", user_id, len(results)
    )
    return results


def get_anomalies_from_db(conn, user_id: str) -> list:
    """Return stored anomaly results for a user, most severe first."""
    rows = conn.execute(
        """SELECT ar.*, t.transaction_date, t.description_raw, t.amount,
                  t.merchant_name, COALESCE(c.name,'Other') AS category_name
           FROM anomaly_results ar
           JOIN transactions t ON ar.transaction_id = t.transaction_id
           LEFT JOIN categories c ON t.category_id = c.category_id
           WHERE ar.user_id = ?
           ORDER BY t.amount DESC""",
        (user_id,),
    ).fetchall()
    return [dict(r) for r in rows]
