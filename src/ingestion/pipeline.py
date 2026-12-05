"""
ARTHALENS — End-to-end ingestion pipeline.

Orchestrates: load → map → validate → clean → deduplicate → store.

This is the single entry point for importing transaction data from
any supported source (CSV, XLSX, pre-loaded DataFrame).

Returns an ImportResult with counts, invalid rows, and errors.
"""

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Union
import io

logger = logging.getLogger(__name__)


@dataclass
class ImportResult:
    """Summary of a completed import operation."""
    user_id: str
    source_file_name: str
    format_name: str = ""
    total_rows: int = 0
    valid_rows: int = 0
    inserted_rows: int = 0
    duplicate_rows: int = 0
    invalid_rows: int = 0
    batch_id: Optional[int] = None
    source_id: Optional[int] = None
    invalid_details: list = field(default_factory=list)
    errors: list = field(default_factory=list)
    success: bool = True

    def __str__(self) -> str:
        return (
            f"Import '{self.source_file_name}' (user={self.user_id}): "
            f"total={self.total_rows}, inserted={self.inserted_rows}, "
            f"duplicates={self.duplicate_rows}, invalid={self.invalid_rows}"
        )


def ingest_file(
    source: Union[str, Path, bytes, io.IOBase],
    user_id: str,
    file_name: str = "",
    db_conn=None,
    db_path: Optional[Path] = None,
    source_type: str = "csv",
    is_synthetic: int = 1,
) -> ImportResult:
    """
    Full ingestion pipeline for a single file.

    Parameters
    ----------
    source      : File path, bytes content, or IO stream.
    user_id     : User identifier (e.g. 'user_001').
    file_name   : Original file name (used for fingerprint + display).
    db_conn     : Existing SQLite connection. If None, opens from db_path.
    db_path     : Path to database file (uses default if None).
    source_type : 'csv', 'xlsx', 'sample', or 'synthetic'.
    is_synthetic: 1 if demo/synthetic data, 0 for real user upload.

    Returns
    -------
    ImportResult
    """
    from src.ingestion.loader import load_file, LoadError, UnsupportedFormatError
    from src.ingestion.column_mapper import build_column_mapping, validate_mapping, detect_format
    from src.ingestion.validator import validate_rows, validation_report
    from src.cleaning.cleaner import clean_rows
    from src.cleaning.deduplicator import add_fingerprints, mark_duplicates
    from src.utils.database import (
        initialize_database, get_or_create_user, get_or_create_source,
        create_upload_batch, update_batch_counts, insert_transactions_bulk,
        get_connection,
    )

    name = file_name or (str(source) if isinstance(source, (str, Path)) else "upload")
    result = ImportResult(user_id=user_id, source_file_name=name)

    # --- Step 0: Database connection ---
    if db_conn is None:
        db_conn = initialize_database(db_path)
    # Ensure user exists
    get_or_create_user(db_conn, user_id, is_synthetic=is_synthetic)

    # --- Step 1: Load file ---
    try:
        df, fmt = load_file(source, file_name=name)
    except (LoadError, UnsupportedFormatError) as exc:
        result.success = False
        result.errors.append(f"Load error: {exc}")
        logger.error("Load failed for '%s': %s", name, exc)
        return result

    result.format_name = fmt
    result.total_rows = len(df)

    if df.empty:
        result.success = False
        result.errors.append("File is empty or contains no data rows.")
        return result

    # --- Step 2: Column mapping ---
    mapping = build_column_mapping(list(df.columns), format_name=fmt)
    mapping_errors = validate_mapping(mapping, fmt)
    if mapping_errors:
        result.success = False
        result.errors.extend(mapping_errors)
        logger.error("Column mapping failed for '%s': %s", name, mapping_errors)
        return result

    # --- Step 3: Validate rows ---
    valid_rows, invalid_rows = validate_rows(df, mapping, user_id=user_id)
    result.valid_rows = len(valid_rows)
    result.invalid_rows = len(invalid_rows)
    result.invalid_details = invalid_rows

    if not valid_rows:
        result.success = False
        result.errors.append("No valid rows after validation.")
        return result

    # --- Step 4: Register source + batch ---
    source_id = get_or_create_source(db_conn, name, source_type, format_name=fmt)
    result.source_id = source_id
    batch_id = create_upload_batch(
        db_conn, user_id, source_id, name,
        total_rows=result.total_rows,
        valid_rows=result.valid_rows,
        duplicate_rows=0,
        invalid_rows=result.invalid_rows,
    )
    result.batch_id = batch_id

    # Inject source/batch IDs into rows
    for row in valid_rows:
        row["source_id"] = source_id
        row["upload_batch_id"] = batch_id

    # --- Step 5: Clean ---
    cleaned = clean_rows(valid_rows)

    # --- Step 6: Fingerprint ---
    add_fingerprints(cleaned, source_file_name=name)

    # --- Step 7: Deduplicate against existing DB fingerprints ---
    # Fetch existing fingerprints for this user to detect DB-level dupes
    existing_fps = set(
        row[0] for row in db_conn.execute(
            "SELECT source_fingerprint FROM transactions WHERE user_id=?", (user_id,)
        ).fetchall()
    )
    dedup = mark_duplicates(cleaned, existing_fingerprints=existing_fps)
    db_dupes = len(dedup["db_dupes"])
    intra_dupes = len(dedup["intra_batch_dupes"])
    result.duplicate_rows = db_dupes + intra_dupes
    unique_rows = dedup["unique"]

    if not unique_rows:
        result.inserted_rows = 0
        update_batch_counts(
            db_conn, batch_id,
            total_rows=result.total_rows,
            valid_rows=result.valid_rows,
            duplicate_rows=result.duplicate_rows,
            invalid_rows=result.invalid_rows,
        )
        logger.info("All rows already in database for '%s'", name)
        return result

    # --- Step 8: Prepare for database insert ---
    db_rows = []
    for row in unique_rows:
        db_rows.append({
            "user_id":            row["user_id"],
            "source_id":          row.get("source_id"),
            "upload_batch_id":    row.get("upload_batch_id"),
            "transaction_date":   row["transaction_date"],
            "description_raw":    row["description_raw"],
            "description_clean":  row.get("description_clean"),
            "merchant_name":      row.get("merchant_name"),
            "amount":             row["amount"],
            "currency":           row.get("currency", "INR"),
            "transaction_type":   row["transaction_type"],
            "category_id":        row.get("category_id"),
            "payment_method":     row.get("payment_method"),
            "transaction_status": row.get("transaction_status", "completed"),
            "balance":            row.get("balance"),
            "is_recurring":       row.get("is_recurring", 0),
            "is_anomaly":         row.get("is_anomaly", 0),
            "source_fingerprint": row["source_fingerprint"],
        })

    # --- Step 9: Insert ---
    insert_result = insert_transactions_bulk(db_conn, db_rows)
    result.inserted_rows = insert_result["inserted"]
    # Additional DB-level duplicates caught at insert time
    result.duplicate_rows += insert_result["duplicates"]

    # --- Step 10: Update batch counts ---
    update_batch_counts(
        db_conn, batch_id,
        total_rows=result.total_rows,
        valid_rows=result.valid_rows,
        duplicate_rows=result.duplicate_rows,
        invalid_rows=result.invalid_rows,
    )

    logger.info(str(result))
    return result


def ingest_sample_dataset(
    db_conn=None,
    db_path: Optional[Path] = None,
) -> list:
    """
    Load all three sample CSV files from data/sample/ as synthetic users.
    Returns list of ImportResult objects.
    """
    from pathlib import Path as _Path
    repo_root = _Path(__file__).resolve().parent.parent.parent
    sample_dir = repo_root / "data" / "sample"

    files = [
        ("bank_a_user_001.csv", "user_001", "Bank A (Debit/Credit)"),
        ("bank_b_user_001.csv", "user_002", "Bank B (Withdrawal/Deposit)"),
        ("synthetic_12_month_statement.csv", "user_003", "12-Month Synthetic"),
    ]

    from src.utils.database import initialize_database as _init_db
    if db_conn is None:
        db_conn = _init_db(db_path)

    results = []
    for fname, uid, _label in files:
        fpath = sample_dir / fname
        if not fpath.exists():
            logger.warning("Sample file not found: %s", fpath)
            continue
        res = ingest_file(
            source=fpath,
            user_id=uid,
            file_name=fname,
            db_conn=db_conn,
            source_type="sample",
            is_synthetic=1,
        )
        results.append(res)
        logger.info("Sample import: %s", res)

    return results
