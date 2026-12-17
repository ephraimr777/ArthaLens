"""
ARTHALENS — Manual category correction.

Allows users to override the automatic category assigned to a transaction.
Manual overrides are stored in the transactions table (category_id updated)
and tracked via a separate is_manual_override column.

The categorizer skips any transaction where is_manual_override = 1,
preserving user corrections across subsequent re-imports.

Audit trail: corrections are logged in the category_corrections table (created here).
"""

import logging
from typing import Optional

logger = logging.getLogger(__name__)

# DDL for the category_corrections audit table
_DDL_CORRECTIONS = """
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

_DDL_ADD_MANUAL_FLAG = """
ALTER TABLE transactions ADD COLUMN is_manual_override INTEGER NOT NULL DEFAULT 0;
"""


def ensure_correction_schema(conn) -> None:
    """
    Create the category_corrections table and is_manual_override column if missing.
    Safe to call multiple times.
    """
    conn.execute(_DDL_CORRECTIONS)
    conn.commit()
    # Add is_manual_override column if not present
    cols = [row[1] for row in conn.execute("PRAGMA table_info(transactions)").fetchall()]
    if "is_manual_override" not in cols:
        conn.execute(_DDL_ADD_MANUAL_FLAG)
        conn.commit()
    logger.info("Correction schema ensured.")


def apply_manual_correction(
    conn,
    transaction_id: int,
    user_id: str,
    new_category_name: str,
    note: str = "",
) -> bool:
    """
    Apply a manual category correction for a specific transaction.

    - Verifies the transaction belongs to user_id (isolation check).
    - Looks up the new_category_name in the categories table.
    - Updates category_id and sets is_manual_override = 1.
    - Inserts a record into category_corrections.

    Returns True if the correction was applied, False if the transaction
    was not found or does not belong to this user.
    """
    # Verify ownership
    txn_row = conn.execute(
        "SELECT transaction_id, category_id, user_id FROM transactions WHERE transaction_id = ? AND user_id = ?",
        (transaction_id, user_id),
    ).fetchone()
    if txn_row is None:
        logger.warning(
            "Correction rejected: transaction_id=%s not found for user_id=%s",
            transaction_id, user_id,
        )
        return False

    # Resolve new category
    cat_row = conn.execute(
        "SELECT category_id FROM categories WHERE name = ?",
        (new_category_name,),
    ).fetchone()
    if cat_row is None:
        logger.warning("Correction rejected: unknown category '%s'", new_category_name)
        return False

    old_cat_id = txn_row["category_id"]
    new_cat_id = cat_row["category_id"]

    with conn:
        conn.execute(
            "UPDATE transactions SET category_id = ?, is_manual_override = 1 WHERE transaction_id = ?",
            (new_cat_id, transaction_id),
        )
        conn.execute(
            """INSERT INTO category_corrections
               (transaction_id, user_id, old_category_id, new_category_id, note)
               VALUES (?, ?, ?, ?, ?)""",
            (transaction_id, user_id, old_cat_id, new_cat_id, note),
        )

    logger.info(
        "Manual correction applied: txn=%s user=%s old_cat=%s new_cat=%s",
        transaction_id, user_id, old_cat_id, new_cat_id,
    )
    return True


def get_corrections_for_user(conn, user_id: str) -> list:
    """Return all manual corrections for a user, most recent first."""
    return conn.execute(
        """SELECT cc.id, cc.transaction_id, cc.corrected_at, cc.note,
                  c_old.name AS old_category, c_new.name AS new_category,
                  t.description_raw, t.amount, t.transaction_date
           FROM category_corrections cc
           LEFT JOIN categories c_old ON cc.old_category_id = c_old.category_id
           JOIN categories c_new ON cc.new_category_id = c_new.category_id
           JOIN transactions t ON cc.transaction_id = t.transaction_id
<<<<<<< HEAD
                                AND t.user_id = cc.user_id
=======
>>>>>>> origin/main
           WHERE cc.user_id = ?
           ORDER BY cc.corrected_at DESC""",
        (user_id,),
    ).fetchall()


def revert_correction(conn, transaction_id: int, user_id: str) -> bool:
    """
    Revert the most recent manual correction for a transaction,
    restoring the original auto-assigned category.
    """
    last = conn.execute(
<<<<<<< HEAD
        """SELECT cc.old_category_id FROM category_corrections cc
           JOIN transactions t ON t.transaction_id = cc.transaction_id
                              AND t.user_id = cc.user_id
           WHERE cc.transaction_id = ? AND cc.user_id = ? AND t.user_id = ?
           ORDER BY cc.id DESC LIMIT 1""",
        (transaction_id, user_id, user_id),
=======
        """SELECT old_category_id FROM category_corrections
           WHERE transaction_id = ? AND user_id = ?
           ORDER BY corrected_at DESC LIMIT 1""",
        (transaction_id, user_id),
>>>>>>> origin/main
    ).fetchone()
    if last is None:
        return False
    with conn:
        conn.execute(
<<<<<<< HEAD
            """UPDATE transactions SET category_id = ?, is_manual_override = 0
               WHERE transaction_id = ? AND user_id = ?""",
            (last["old_category_id"], transaction_id, user_id),
=======
            "UPDATE transactions SET category_id = ?, is_manual_override = 0 WHERE transaction_id = ?",
            (last["old_category_id"], transaction_id),
>>>>>>> origin/main
        )
    return True
