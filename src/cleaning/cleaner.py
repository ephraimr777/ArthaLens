"""
ARTHALENS — Data cleaning and normalization.

Takes validated rows (output of validator.validate_rows) and produces
cleaned, normalized rows ready for deduplication and database storage.

Responsibilities
----------------
- Normalize transaction dates (ensure ISO8601 YYYY-MM-DD)
- Clean description text (strip noise, normalize whitespace)
- Normalize amounts (ensure positive float)
- Standardize transaction_type to 'debit' | 'credit'
- Detect payment method from description (UPI, POS, NEFT, IMPS, BBPS, ATM)
- Extract merchant name from description (delegated to merchant_normalizer)
- Preserve description_raw unchanged
- Populate description_clean

IMPORTANT: Cleaning never discards rows. It may mark rows as 'needs_review'
but always returns them. Ambiguous records must remain visible.
"""

import re
import logging
from typing import Optional

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Payment method detection patterns
# ---------------------------------------------------------------------------

_PAYMENT_METHOD_PATTERNS = [
    (r"\bUPI\b",              "UPI"),
    (r"\bIMPS\b",             "IMPS"),
    (r"\bNEFT\b",             "NEFT"),
    (r"\bRTGS\b",             "RTGS"),
    (r"\bPOS\b",              "POS"),
    (r"\bATM\b",              "ATM"),
    (r"\bBBPS\b",             "BBPS"),
    (r"\bPHONEPE\b",          "UPI"),
    (r"\bGPAY\b",             "UPI"),
    (r"\bPAYTM\b",            "UPI"),
    (r"\bACH\b",              "ACH"),
    (r"\bECS\b",              "ECS"),
    (r"\bCHEQUE\b",           "CHEQUE"),
    (r"\bCHQ\b",              "CHEQUE"),
]

_PM_COMPILED = [(re.compile(p, re.IGNORECASE), name) for p, name in _PAYMENT_METHOD_PATTERNS]


def detect_payment_method(description: str) -> Optional[str]:
    """Extract payment method from description string."""
    for pattern, method in _PM_COMPILED:
        if pattern.search(description):
            return method
    return None


# ---------------------------------------------------------------------------
# Description cleaning
# ---------------------------------------------------------------------------

# Reference-number noise patterns to strip (keeps the meaningful part)
_NOISE_PATTERNS = [
    r"UPI/\d+/",           # UPI transaction IDs
    r"IMPS/P2A/\d+/",      # IMPS reference numbers
    r"NEFT/\w+/",
    r"POS\s*\d+\s*",       # POS terminal numbers like "POS 9104 "
    r"\bOLA\*ORDER\d+\b",  # OLA order codes → keep "OLA"
    r"\bZEPTO\*ORDER\d+\b",
    r"\bYES\b",
    r"\bokicici\b",
    r"\bokaxis\b",
    r"\bybl\b",
    r"\bpaytm\b",
    r"\bphonepe\b",
    r"\bupi\b",
    r"/upi$",
]

_NOISE_COMPILED = [re.compile(p, re.IGNORECASE) for p in _NOISE_PATTERNS]

# Multi-space normalizer
_MULTI_SPACE = re.compile(r"\s{2,}")


def clean_description(raw: str) -> str:
    """
    Produce a clean, human-readable version of a transaction description.
    Does NOT modify the raw value — raw is always preserved separately.
    """
    text = str(raw).strip()

    # Normalize whitespace
    text = _MULTI_SPACE.sub(" ", text)

    # Remove noise substrings
    for pat in _NOISE_COMPILED:
        text = pat.sub(" ", text)

    # Collapse again after removals
    text = _MULTI_SPACE.sub(" ", text).strip()

    # Strip trailing slashes and punctuation
    text = text.rstrip("/-,.")

    # Upper-case for consistency
    text = text.upper().strip()

    return text if text else raw.strip().upper()


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def clean_rows(validated_rows: list) -> list:
    """
    Clean and normalize a list of validated row dicts.

    Input:  list of dicts from validator.validate_rows (valid_rows)
    Output: list of dicts with added/updated fields:
      - description_clean (str)
      - payment_method (str | None)
      - merchant_name (str | None)  — populated here as placeholder,
                                       merchant_normalizer fills it properly
    """
    from src.cleaning.merchant_normalizer import normalize_merchant

    cleaned = []
    for row in validated_rows:
        raw_desc = row["description_raw"]

        desc_clean = clean_description(raw_desc)
        payment_method = detect_payment_method(raw_desc)
        merchant_name = normalize_merchant(raw_desc)

        cleaned_row = {
            **row,
            "description_clean": desc_clean,
            "payment_method":     payment_method,
            "merchant_name":      merchant_name,
            # Fields needed for DB (will be set in ingestion pipeline)
            "source_id":          row.get("source_id"),
            "upload_batch_id":    row.get("upload_batch_id"),
            "category_id":        None,
            "transaction_status": "completed",
            "is_recurring":       0,
            "is_anomaly":         0,
        }
        cleaned.append(cleaned_row)

    logger.info("Cleaned %d rows", len(cleaned))
    return cleaned
