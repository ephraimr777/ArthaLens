"""
ARTHALENS — SHA-256 transaction deduplication.

Generates a source-aware fingerprint for each cleaned transaction row.
The fingerprint is stored in the database as `source_fingerprint` with a
UNIQUE constraint — the database enforces no-duplicate at insert time.

Fingerprint composition
-----------------------
  SHA-256( user_id + "||" + source_file_name + "||" + transaction_date
           + "||" + description_raw.upper().strip()
           + "||" + str(round(amount, 2)) )

Design decisions
----------------
- Including source_file_name prevents collisions when two different banks
  happen to have the same description + amount on the same date.
- Using description_raw (not description_clean) avoids false deduplication
  from cleaning differences across re-imports.
- Rounding amount to 2 dp avoids float representation drift.
- The database UNIQUE constraint on source_fingerprint is the final
<<<<<<< HEAD
  enforcement layer. Only that conflict is treated as a duplicate; other
  constraint violations are surfaced by the database layer.
=======
  enforcement layer. This module computes the fingerprint — the database
  rejects duplicates silently via INSERT OR IGNORE.
>>>>>>> origin/main

Legitimate transactions that share the same date, description and amount
are DIFFERENT transactions only if they appear in DIFFERENT source files
or for DIFFERENT users. Within the same source file and user, identical
(date, description, amount) rows ARE duplicates — the sample data confirms
this is not a legitimate scenario (re-imports of the same file should not
double-count).
"""

import hashlib
from typing import Optional


def compute_fingerprint(
    user_id: str,
    source_file_name: str,
    transaction_date: str,
    description_raw: str,
    amount: float,
) -> str:
    """
    Compute a deterministic SHA-256 fingerprint for a transaction.
    Returns a 64-character hex string.
    """
    parts = [
        str(user_id).strip(),
        str(source_file_name).strip(),
        str(transaction_date).strip(),
        str(description_raw).upper().strip(),
        str(round(float(amount), 2)),
    ]
    raw = "||".join(parts)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def add_fingerprints(
    cleaned_rows: list,
    source_file_name: str,
) -> list:
    """
    Add `source_fingerprint` to every row in cleaned_rows.
    Rows must already have: user_id, transaction_date, description_raw, amount.

    Returns the same list (mutated in place for efficiency) — also returned
    for a functional style.
    """
    for row in cleaned_rows:
        row["source_fingerprint"] = compute_fingerprint(
            user_id=row["user_id"],
            source_file_name=source_file_name,
            transaction_date=row["transaction_date"],
            description_raw=row["description_raw"],
            amount=row["amount"],
        )
    return cleaned_rows


def mark_duplicates(
    rows: list,
    existing_fingerprints: Optional[set] = None,
) -> dict:
    """
    Mark rows as duplicates within the current batch AND against
    already-known fingerprints from the database.

    Returns:
        {
          'unique': [row, ...],           — rows with no prior fingerprint
          'intra_batch_dupes': [row, ...], — duplicates within this batch
          'db_dupes': [row, ...],          — already in database
        }

    Note: 'unique' may still hit the UNIQUE constraint if the database is
<<<<<<< HEAD
    checked concurrently. The database-level fingerprint constraint is the final guard.
=======
    checked concurrently. The DB-level INSERT OR IGNORE is the final guard.
>>>>>>> origin/main
    """
    if existing_fingerprints is None:
        existing_fingerprints = set()

    seen_in_batch: set = set()
    unique = []
    intra_batch_dupes = []
    db_dupes = []

    for row in rows:
        fp = row.get("source_fingerprint")
        if fp is None:
            # Fingerprint must exist — skip with a warning
            import logging
            logging.getLogger(__name__).warning(
                "Row missing source_fingerprint — skipping: %s", row.get("description_raw")
            )
            continue

        if fp in existing_fingerprints:
            db_dupes.append(row)
        elif fp in seen_in_batch:
            intra_batch_dupes.append(row)
        else:
            seen_in_batch.add(fp)
            unique.append(row)

    return {
        "unique": unique,
        "intra_batch_dupes": intra_batch_dupes,
        "db_dupes": db_dupes,
    }
