"""
ARTHALENS — Column mapping for different bank statement formats.

Each bank statement format maps its native column names to ARTHALENS's
canonical internal field names.  The mapper also handles the case where
a file has completely unknown headers and tries a best-effort auto-match.

Canonical internal names
------------------------
  date            — transaction date string (pre-normalization)
  description     — raw transaction narrative
  debit           — withdrawal / debit amount (positive number or empty)
  credit          — deposit / credit amount (positive number or empty)
  balance         — running balance (may be absent)
  ref_no          — reference / cheque number (optional)
  value_date      — value date (optional, Bank B only)
  dr_cr_flag      — 'DR' or 'CR' string indicator (Bank C)
  amount_single   — single amount column (Bank C uses this + dr_cr_flag)
"""

import re
from typing import Optional

# ---------------------------------------------------------------------------
# Named format profiles
# ---------------------------------------------------------------------------

# Bank A: Date, Description, Debit, Credit, Balance
BANK_A_MAP = {
    "date":        ["date"],
    "description": ["description"],
    "debit":       ["debit"],
    "credit":      ["credit"],
    "balance":     ["balance"],
}

# Bank B: Txn Date, Value Date, Narration, Withdrawal Amt, Deposit Amt, Closing Balance
BANK_B_MAP = {
    "date":        ["txn date", "transaction date"],
    "value_date":  ["value date"],
    "description": ["narration", "description", "remarks"],
    "debit":       ["withdrawal amt", "withdrawal amount", "debit amount", "debit"],
    "credit":      ["deposit amt", "deposit amount", "credit amount", "credit"],
    "balance":     ["closing balance", "balance"],
}

# Bank C: Sl. No., Transaction Date, Value Date, Description, Chq/Ref No., Amount, Dr/Cr, Balance, Dr/Cr
# This format uses a single Amount column + a Dr/Cr flag column.
BANK_C_MAP = {
    "date":          ["transaction date", "txn date", "date"],
    "value_date":    ["value date"],
    "description":   ["description", "narration", "transaction details"],
    "ref_no":        ["chq /ref no.", "chq/ref no.", "ref no", "ref no.", "reference number"],
    "amount_single": ["amount"],
    "dr_cr_flag":    ["dr / cr", "dr/cr", "type"],
    "balance":       ["balance"],
}

# Generic / unknown — broad set of aliases
GENERIC_MAP = {
    "date": [
        "date", "transaction date", "txn date", "value date",
        "trans date", "posting date",
    ],
    "description": [
        "description", "narration", "transaction details", "remarks",
        "particular", "particulars", "details", "transaction narration",
    ],
    "debit": [
        "debit", "debit amount", "withdrawal", "withdrawal amt",
        "withdrawal amount", "dr", "spent", "payment",
    ],
    "credit": [
        "credit", "credit amount", "deposit", "deposit amt",
        "deposit amount", "cr", "received", "income",
    ],
    "balance": [
        "balance", "closing balance", "available balance",
        "running balance", "current balance",
    ],
    "amount_single": ["amount"],
    "dr_cr_flag": ["dr / cr", "dr/cr", "type", "transaction type"],
    "ref_no": [
        "ref no", "ref no.", "reference number", "chq no",
        "chq /ref no.", "chq/ref no.",
    ],
}

# Format detection priority (most specific first)
FORMAT_PROFILES = {
    "bank_c": BANK_C_MAP,
    "bank_b": BANK_B_MAP,
    "bank_a": BANK_A_MAP,
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _normalize_col(col: str) -> str:
    """Lower-case, strip whitespace and collapse multiple spaces."""
    return re.sub(r"\s+", " ", col.strip().lower())


def detect_format(raw_columns: list) -> str:
    """
    Detect which bank format best matches the supplied column list.
    Returns 'bank_a', 'bank_b', 'bank_c', or 'generic'.
    """
    normed = {_normalize_col(c) for c in raw_columns}

    # Bank C: has single amount + dr/cr flag
    if any(c in normed for c in ["dr / cr", "dr/cr"]) and "amount" in normed:
        return "bank_c"

    # Bank B: has 'narration' or 'withdrawal amt' or 'deposit amt'
    if any(c in normed for c in ["narration", "withdrawal amt", "deposit amt", "closing balance"]):
        return "bank_b"

    # Bank A: has 'description', 'debit', 'credit', 'balance' (simple 5-col)
    if ("description" in normed and "debit" in normed and "credit" in normed):
        return "bank_a"

    return "generic"


def build_column_mapping(raw_columns: list, format_name: Optional[str] = None) -> dict:
    """
    Build a mapping from canonical internal field names → actual DataFrame column names.
    Returns a dict like {'date': 'Date', 'description': 'Narration', ...}.
    Fields not found will be absent from the returned dict.
    """
    if format_name is None:
        format_name = detect_format(raw_columns)

    # Choose the right alias map
    if format_name in FORMAT_PROFILES:
        alias_map = FORMAT_PROFILES[format_name]
    else:
        alias_map = GENERIC_MAP

    # Build lookup: normalized alias → original column name
    normed_to_original = {_normalize_col(c): c for c in raw_columns}

    result: dict = {}
    for canonical, aliases in alias_map.items():
        for alias in aliases:
            if alias in normed_to_original:
                result[canonical] = normed_to_original[alias]
                break  # first match wins

    return result


def validate_mapping(mapping: dict, format_name: str) -> list:
    """
    Check that required fields are present in the mapping.
    Returns a list of error strings (empty = OK).
    """
    errors = []
    required_all = ["date", "description"]
    # Must have either debit+credit OR amount_single+dr_cr_flag
    has_debit_credit = "debit" in mapping or "credit" in mapping
    has_single_amount = "amount_single" in mapping

    for field in required_all:
        if field not in mapping:
            errors.append(f"Required column not found: '{field}'")

    if not has_debit_credit and not has_single_amount:
        errors.append(
            "No amount column detected. Expected 'Debit'/'Credit' or 'Amount' + 'Dr/Cr' flag."
        )
<<<<<<< HEAD
    elif has_single_amount and "dr_cr_flag" not in mapping:
        errors.append("Single amount column requires a Dr/Cr flag column.")
=======
>>>>>>> origin/main

    return errors
