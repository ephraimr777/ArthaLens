"""
ARTHALENS — Transaction validation.

Takes a raw DataFrame (after column mapping) and validates each row.
Returns:
  - valid_rows:   list of dicts ready for the cleaning pipeline
  - invalid_rows: list of dicts with 'row_index', 'raw_data', 'errors'

Validation rules
----------------
1.  date:        required; must be parseable as a date.
2.  description: required; must be non-empty after stripping.
3.  amount:      either debit or credit (or both) must be present.
                 Both may not be simultaneously non-zero on the same row.
                 Amount must be a positive number (> 0).
                 For Bank C: amount_single must be present and > 0;
                             dr_cr_flag must be 'DR' or 'CR'.
4.  balance:     optional; if present must be numeric.
5.  currency:    always 'INR' for these datasets (injected, not validated from file).

Ambiguous / borderline rows are flagged but not silently dropped.
"""

import re
import logging
import math
from typing import Optional, Tuple

import pandas as pd

logger = logging.getLogger(__name__)

# Date formats tried in order
_DATE_FORMATS = [
    "%Y-%m-%d",
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%d/%m/%y",
    "%d-%m-%y",
    "%m/%d/%Y",
    "%Y/%m/%d",
    "%d %b %Y",
    "%d-%b-%Y",
    "%d %B %Y",
]

# Date formats that may include time component (Bank C)
_DATETIME_FORMATS = [
    "%d-%m-%Y %H:%M:%S",
    "%Y-%m-%d %H:%M:%S",
    "%d/%m/%Y %H:%M:%S",
]


def _parse_date(raw: str) -> Optional[str]:
    """
    Try to parse a date string.  Returns ISO8601 'YYYY-MM-DD' or None.
    """
    if not raw or str(raw).strip() in ("", "nan", "None", "NaT"):
        return None
    s = str(raw).strip()
    # Try datetime formats first (Bank C has timestamps)
    for fmt in _DATETIME_FORMATS:
        try:
            return pd.to_datetime(s, format=fmt).strftime("%Y-%m-%d")
        except (ValueError, TypeError):
            pass
    # Try date-only formats
    for fmt in _DATE_FORMATS:
        try:
            return pd.to_datetime(s, format=fmt).strftime("%Y-%m-%d")
        except (ValueError, TypeError):
            pass
    # Last resort: pandas auto-parse
    try:
        return pd.to_datetime(s, dayfirst=True).strftime("%Y-%m-%d")
    except Exception:
        return None


def _parse_amount(raw, allow_zero: bool = False) -> Optional[float]:
    """
    Parse a finite numeric value. Transaction amounts must be non-zero;
    balances may be zero or negative.
    Strips currency symbols, commas, spaces.
    """
    if raw is None or str(raw).strip() in ("", "nan", "None"):
        return None
    s = str(raw).strip()
    # Remove currency symbols and commas
    s = re.sub(r"[₹$€£,\s]", "", s)
    # Handle parentheses as negative (some formats use this)
    if s.startswith("(") and s.endswith(")"):
        s = "-" + s[1:-1]
    try:
        val = float(s)
        if not math.isfinite(val) or (val == 0 and not allow_zero):
            return None
        return val
    except ValueError:
        return None


def _determine_amount_and_type(
    row_data: dict, mapping: dict
) -> Tuple[Optional[float], Optional[str], list]:
    """
    Extract amount and transaction_type ('debit' or 'credit') from a row.
    Uses the column mapping to understand the format.

    Returns (amount, transaction_type, errors).
    """
    errors = []

    # Bank C: single amount column + dr_cr_flag
    if "amount_single" in mapping:
        amt_raw = row_data.get(mapping.get("amount_single", ""))
        flag_raw = row_data.get(mapping.get("dr_cr_flag", ""), "")
        amt = _parse_amount(amt_raw)
        if amt is None:
            errors.append(f"Invalid or missing amount: '{amt_raw}'")
            return None, None, errors
        if amt < 0:
            errors.append(f"Single-column amount must be positive: '{amt_raw}'")
            return None, None, errors
        flag = str(flag_raw).strip().upper().replace(" ", "")
        if flag in ("DR", "DEBIT", "D", "DR."):
            txn_type = "debit"
        elif flag in ("CR", "CREDIT", "C", "CR."):
            txn_type = "credit"
        else:
            errors.append(f"Invalid or missing Dr/Cr flag: '{flag_raw}'")
            return None, None, errors
        return amt, txn_type, errors

    # Debit + Credit columns
    debit_col = mapping.get("debit")
    credit_col = mapping.get("credit")

    debit_val = _parse_amount(row_data.get(debit_col)) if debit_col else None
    credit_val = _parse_amount(row_data.get(credit_col)) if credit_col else None

    if debit_val is not None and credit_val is not None:
        # Both non-zero — this is unusual
        errors.append(
            f"Both debit ({debit_val}) and credit ({credit_val}) are non-zero on the same row."
        )
        return None, None, errors

    if debit_val is not None:
        if debit_val < 0:
            errors.append(f"Debit amount must be positive: {debit_val}")
            return None, None, errors
        return debit_val, "debit", errors

    if credit_val is not None:
        if credit_val < 0:
            errors.append(f"Credit amount must be positive: {credit_val}")
            return None, None, errors
        return credit_val, "credit", errors

    # Neither — amount missing
    errors.append("No amount found in debit or credit columns.")
    return None, None, errors


def validate_rows(
    df: pd.DataFrame,
    mapping: dict,
    user_id: str = "unknown",
) -> Tuple[list, list]:
    """
    Validate every row in a mapped DataFrame.

    Parameters
    ----------
    df      : Raw DataFrame with original column names.
    mapping : Column mapping from column_mapper.build_column_mapping().
    user_id : User identifier to inject into validated rows.

    Returns
    -------
    valid_rows   : list of dicts with canonical fields
    invalid_rows : list of dicts with 'row_index', 'raw_data', 'errors'
    """
    valid_rows = []
    invalid_rows = []

    date_col = mapping.get("date")
    desc_col = mapping.get("description")
    bal_col  = mapping.get("balance")

    for idx, row in df.iterrows():
        row_dict = row.to_dict()
        errors = []

        # --- Date ---
        raw_date = str(row_dict.get(date_col, "")).strip() if date_col else ""
        parsed_date = _parse_date(raw_date)
        if parsed_date is None:
            errors.append(f"Invalid or missing date: '{raw_date}'")

        # --- Description ---
        raw_desc = str(row_dict.get(desc_col, "")).strip() if desc_col else ""
        if not raw_desc or raw_desc.lower() in ("nan", "none", ""):
            errors.append("Missing transaction description.")
            raw_desc = ""

        # --- Amount ---
        amount, txn_type, amt_errors = _determine_amount_and_type(row_dict, mapping)
        errors.extend(amt_errors)

        # --- Balance (optional) ---
        balance = None
        balance_raw = row_dict.get(bal_col) if bal_col else None
        balance_text = str(balance_raw).strip() if balance_raw is not None else ""
        if balance_text.lower() not in ("", "nan", "none", "nat"):
            balance = _parse_amount(balance_raw, allow_zero=True)
            if balance is None:
                errors.append(f"Invalid balance: '{balance_raw}'")

        # --- Collect ---
        if errors:
            invalid_rows.append({
                "row_index": idx,
                "raw_data": row_dict,
                "errors": errors,
            })
        else:
            valid_rows.append({
                "user_id":           user_id,
                "transaction_date":  parsed_date,
                "description_raw":   raw_desc,
                "amount":            amount,
                "transaction_type":  txn_type,
                "balance":           balance,
                "currency":          "INR",
                "_raw_row":          row_dict,  # preserved for cleaning pipeline
            })

    logger.info(
        "Validation complete — valid: %d, invalid: %d",
        len(valid_rows), len(invalid_rows),
    )
    return valid_rows, invalid_rows


def validation_report(invalid_rows: list) -> str:
    """Return a human-readable summary of validation failures."""
    if not invalid_rows:
        return "All rows passed validation."
    lines = [f"Validation failures: {len(invalid_rows)} row(s)\n"]
    for entry in invalid_rows[:20]:  # limit to first 20 for readability
        lines.append(f"  Row {entry['row_index']}: {'; '.join(entry['errors'])}")
    if len(invalid_rows) > 20:
        lines.append(f"  ... and {len(invalid_rows) - 20} more.")
    return "\n".join(lines)
