"""
ARTHALENS — Rule-based transaction categorizer.

Assigns one of 18 predefined categories to each transaction using a
priority-ordered pipeline:

Priority 1 (highest): Manual override stored in DB (category_id already set + is_manual flag)
Priority 2: Exact merchant_name match in merchant_rules table
Priority 3: Category hint from merchant_normalizer (derived from description regex)
Priority 4: Pattern matching on description_raw using category rules
Priority 5: Transaction type heuristics (credit → income, ATM → Cash Withdrawals)
Priority 6: Fallback → 'Other'

Internal transfer handling
--------------------------
- P2P transfers (no merchant, UPI/IMPS patterns with person names) → Transfers
<<<<<<< HEAD
- Known self/own-account and bank transfer narratives → Transfers
=======
- Internal bank transfers (same user, opposite amounts on same date) → Transfers
>>>>>>> origin/main
- Refunds / reversals → Refunds

Income classification
---------------------
- credit transactions → check if it matches Salary, Refund, or Dividend patterns
- If none match → Salary & Income (conservative — a credit is income unless we
  can specifically identify it as a refund or transfer)

Double-counting protection
--------------------------
- Transfers are tagged category_type='transfer' and are EXCLUDED from income/expense sums
- Refunds are tagged category_type='income' but are reported separately from Salary

The categorizer writes category_id back to the transactions table in SQLite.
"""

import re
import logging
from typing import Optional

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Category rules — ordered by priority within each category
# (pattern, category_name, match_on)
# match_on: 'description' | 'merchant' | 'both'
# ---------------------------------------------------------------------------

_CATEGORY_RULES = [
    # === TRANSFERS — only explicit non-merchant patterns here ===
    # Note: generic UPI/IMPS P2P patterns are handled by _is_p2p() heuristic
    # (after the rules table), so specific merchants like LANDLORD/RENT/RAPIDO
    # are matched by their merchant rules first.
<<<<<<< HEAD
    ("\\b(?:NEFT|IMPS|RTGS)\\b.*\\b(?:TRANSFER|TRF)\\b",
                                           "Transfers",         "description"),
    ("P2P",                                "Transfers",         "description"),
    # Internal bank transfers
    ("SELF TRANSFER|OWN ACCOUNT|TRANSFER TO (?:OWN|SELF) ACCOUNT|(?:OWN|SELF) ACCOUNT TRANSFER",
                                           "Transfers",         "description"),
=======
    ("NEFT.*TRANSFER",                     "Transfers",         "description"),
    ("P2P",                                "Transfers",         "description"),
    # Internal bank transfers
    ("SELF TRANSFER",                      "Transfers",         "description"),
    ("OWN ACCOUNT",                        "Transfers",         "description"),
>>>>>>> origin/main

    # === REFUNDS ===
    ("REFUND",                             "Refunds",           "description"),
    ("REVERSAL",                           "Refunds",           "description"),
    ("CASHBACK",                           "Refunds",           "description"),
    ("CHARGEBACK",                         "Refunds",           "description"),

    # === SALARY & INCOME ===
    ("SALARY",                             "Salary & Income",   "description"),
    ("PAYROLL",                            "Salary & Income",   "description"),
    ("NEFT.*SALARY",                       "Salary & Income",   "description"),
    ("DIVIDEND",                           "Salary & Income",   "description"),
    ("FREELANCE",                          "Salary & Income",   "description"),
    ("INTEREST CREDIT",                    "Salary & Income",   "description"),

    # === GROCERIES ===
    ("BLINKIT|ZEPTO|BIGBASKET|GROFERS|DMART|JIOMART|MILKBASKET|NATURE.S BASKET|RELIANCE FRESH|SPENCERS",
                                           "Groceries",         "description"),
    ("SWIGGY INSTAMART",                   "Groceries",         "description"),

    # === FOOD & DINING ===
    ("SWIGGY|ZOMATO|DOMINOS|DOMINO.S|MCDONALD.S?|MCDONALDS\\*|BURGER KING|KFC|PIZZA HUT|SUBWAY|STARBUCKS|CAFE COFFEE DAY|CCD|BBQ NATION|FAASOS",
                                           "Food & Dining",     "description"),

    # === TRANSPORTATION ===
    ("\\bOLA\\b|\\bUBER\\b|RAPIDO|YULU",  "Transportation",    "description"),
    ("IRCTC|INDIAN RAILWAYS",              "Transportation",    "description"),
    ("PETROL|FUEL|HP PETROL|INDIAN OIL|BHARAT PETROL|BPCL|HPCL",
                                           "Transportation",    "description"),
    ("METRO|BMTC|DTC|BUS",                 "Transportation",    "description"),

    # === UTILITIES ===
    ("BBPS",                               "Utilities",         "description"),
    ("ELECTRICITY|BESCOM|BSES|TATA POWER|ADANI|MSEDCL|MSEB",
                                           "Utilities",         "description"),
    ("AIRTEL|\\bJIO\\b|VODAFONE|\\bVI\\b|BSNL|ACT FIBERNET|HATHWAY",
                                           "Utilities",         "description"),
    ("RECHARGE|MOBILE BILL|POSTPAID",      "Utilities",         "description"),
    ("WATER BILL|GAS BILL|PIPED GAS",      "Utilities",         "description"),

    # === SUBSCRIPTIONS ===
    ("NETFLIX|SPOTIFY|AMAZON PRIME|PRIME VIDEO|HOTSTAR|DISNEY|SONYLIV|ZEE5|YOUTUBE PREMIUM|GOOGLE ONE|APPLE ONE",
                                           "Subscriptions",     "description"),
    ("SUBSCRIPTION|MEMBERSHIP",            "Subscriptions",     "description"),

    # === INVESTMENTS ===
    ("GROWW|ZERODHA|UPSTOX|COIN|PAYTM MONEY",
                                           "Investments",       "description"),
    ("\\bSIP\\b",                          "Investments",       "description"),
    ("MUTUAL FUND|NIFTY|SENSEX|EQUITY|DEMAT",
                                           "Investments",       "description"),

    # === SHOPPING ===
    ("FLIPKART|AMAZON|MYNTRA|AJIO|NYKAA|MEESHO|SNAPDEAL",
                                           "Shopping",          "description"),
    ("PUMA|ADIDAS|NIKE|H&M|ZARA|WESTSIDE|MAX FASHION|PANTALOONS",
                                           "Shopping",          "description"),
    ("DECATHLON|CROMA|VIJAY SALES|RELIANCE DIGITAL",
                                           "Shopping",          "description"),

    # === HEALTHCARE ===
    ("APOLLO|1MG|ONE MG|MEDPLUS|NETMEDS|PHARMEASY|PRACTO",
                                           "Healthcare",        "description"),
    ("HOSPITAL|CLINIC|PHARMACY|MEDICAL|DIAGNOSTIC|LAB TEST",
                                           "Healthcare",        "description"),

    # === EDUCATION ===
    ("BYJU|UNACADEMY|COURSERA|UDEMY|WHITEHAT",
                                           "Education",         "description"),
    ("TUITION|SCHOOL FEE|COLLEGE FEE|LIBRARY",
                                           "Education",         "description"),

    # === ENTERTAINMENT ===
    ("PVR|INOX|BOOKMYSHOW|TICKETING",      "Entertainment",     "description"),
    ("GAMING|STEAM|PLAYSTATION|XBOX",      "Entertainment",     "description"),

    # === TRAVEL ===
    ("MAKEMYTRIP|GOIBIBO|YATRA|CLEARTRIP",  "Travel",           "description"),
    ("AIR INDIA|INDIGO|SPICEJET|VISTARA|GO FIRST",
                                            "Travel",           "description"),
    ("OYO|AIRBNB|HOTEL|RESORT",             "Travel",           "description"),

    # === PERSONAL CARE ===
    ("GYM|YOGA|SALON|URBAN CLAP|URBAN COMPANY|CULTFIT|CURE.FIT",
                                           "Personal Care",     "description"),
    ("BEAUTY|COSMETIC|SPA|GROOMING",        "Personal Care",    "description"),

    # === HOUSING & RENT ===
    ("\\bRENT\\b",                         "Housing & Rent",    "description"),
    ("MAINTENANCE|SOCIETY FEE|HOA",        "Housing & Rent",    "description"),
    ("LANDLORD",                           "Housing & Rent",    "description"),

    # === CASH WITHDRAWALS ===
    ("\\bATM\\b",                          "Cash Withdrawals",  "description"),
    ("CASH WITHDRAWAL|CASH WD",            "Cash Withdrawals",  "description"),

    # === GATEWAY-PREFIXED MERCHANTS (PAYTM*, PHONEPE*, GPAY*, BHIM*) ===
    # Match the merchant part AFTER the gateway prefix
    ("(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\\*OLA",        "Transportation",   "description"),
    ("(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\\*UBER",       "Transportation",   "description"),
    ("(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\\*RAPIDO",     "Transportation",   "description"),
    ("(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\\*SWIGGY",     "Food & Dining",    "description"),
    ("(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\\*ZOMATO",     "Food & Dining",    "description"),
    ("(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\\*DOMINO",     "Food & Dining",    "description"),
    ("(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\\*MCDONALD",   "Food & Dining",    "description"),
    ("(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\\*KFC",        "Food & Dining",    "description"),
    ("(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\\*PIZZA",      "Food & Dining",    "description"),
    ("(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\\*BLINKIT",    "Groceries",        "description"),
    ("(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\\*ZEPTO",      "Groceries",        "description"),
    ("(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\\*BIGBASKET",  "Groceries",        "description"),
    ("(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\\*AMAZON",     "Shopping",         "description"),
    ("(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\\*FLIPKART",   "Shopping",         "description"),
    ("(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\\*INTERNET",   "Utilities",        "description"),
    ("(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\\*AIRTEL",     "Utilities",        "description"),
    ("(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\\*JIO",        "Utilities",        "description"),
    ("(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\\*NETF",       "Subscriptions",    "description"),
    ("(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\\*SPOTIFY",    "Subscriptions",    "description"),

    # === UPI-ref-MERCHANT format (UPI-MCDONALDS-887890, UPI-OLA-ref) ===
    ("UPI[-]OLA[-]\\d+",                 "Transportation",    "description"),
    ("UPI[-]UBER[-]\\d+",                "Transportation",    "description"),
    ("UPI[-]RAPIDO[-]\\d+",              "Transportation",    "description"),
    ("UPI[-]SWIGGY[-]\\d+",              "Food & Dining",     "description"),
    ("UPI[-]ZOMATO[-]\\d+",              "Food & Dining",     "description"),
    ("UPI[-]DOMINO",                     "Food & Dining",     "description"),
    ("UPI[-]MCDONALD",                   "Food & Dining",     "description"),
    ("UPI[-]BLINKIT[-]\\d+",             "Groceries",         "description"),
    ("UPI[-]ZEPTO[-]\\d+",               "Groceries",         "description"),
    ("UPI[-]NETFLIX[-]\\d+",             "Subscriptions",     "description"),
    ("UPI[-]SPOTIFY[-]\\d+",             "Subscriptions",     "description"),
    ("UPI[-]GROWW[-]\\d+",               "Investments",       "description"),

    # === UPI-slash-MERCHANT format (UPI/621427/MCDONALDS/oksbi) ===
    # These are merchant payments via UPI with slash delimiters — NOT person-to-person
    ("UPI/\\d+/OLA",                     "Transportation",    "description"),
    ("UPI/\\d+/UBER",                    "Transportation",    "description"),
    ("UPI/\\d+/RAPIDO",                  "Transportation",    "description"),
    ("UPI/\\d+/SWIGGY",                  "Food & Dining",     "description"),
    ("UPI/\\d+/ZOMATO",                  "Food & Dining",     "description"),
    ("UPI/\\d+/DOMINO",                  "Food & Dining",     "description"),
    ("UPI/\\d+/MCDONALD",               "Food & Dining",     "description"),
    ("UPI/\\d+/KFC",                     "Food & Dining",     "description"),
    ("UPI/\\d+/BLINKIT",                 "Groceries",         "description"),
    ("UPI/\\d+/ZEPTO",                   "Groceries",         "description"),
    ("UPI/\\d+/BIGBASKET",               "Groceries",         "description"),
    ("UPI/\\d+/NETFLIX",                 "Subscriptions",     "description"),
    ("UPI/\\d+/SPOTIFY",                 "Subscriptions",     "description"),
    ("UPI/\\d+/GROWW",                   "Investments",       "description"),
    ("UPI/\\d+/AMAZON",                  "Shopping",          "description"),
    ("UPI/\\d+/FLIPKART",                "Shopping",          "description"),

    # Internet / broadband
    ("\\bINTERNET\\b",                   "Utilities",         "description"),
    ("\\bBROADBAND\\b",                  "Utilities",         "description"),
]

# Compile all patterns
_COMPILED_RULES = [
    (re.compile(pat, re.IGNORECASE), cat)
    for pat, cat, _ in _CATEGORY_RULES
]

# Income category names
_INCOME_CATEGORIES = {"Salary & Income", "Refunds"}
# Transfer category names
_TRANSFER_CATEGORIES = {"Transfers"}


<<<<<<< HEAD
def _category_matches_transaction_type(category_name: str, transaction_type: str) -> bool:
    if category_name in _TRANSFER_CATEGORIES:
        return True
    if category_name in _INCOME_CATEGORIES:
        return transaction_type == "credit"
    return transaction_type == "debit"


=======
>>>>>>> origin/main
# ---------------------------------------------------------------------------
# P2P Transfer detection (consistent with merchant_normalizer)
# ---------------------------------------------------------------------------

_P2P_RE = re.compile(
    r"(UPI/\d+/[A-Z ]{3,}/|IMPS/P2A/\d+/|\bP2P\b)", re.IGNORECASE
)
# UPI-ref-PERSONNAME format (dash-delimited with person name): UPI-130483-NEHA GUPTA
_P2P_DASH_RE = re.compile(
    r"^UPI[-]\d+[-][A-Z][A-Z ]{2,}$", re.IGNORECASE
)
_KNOWN_MERCHANTS_RE = re.compile(
    r"(swiggy|zomato|netflix|amazon|flipkart|blinkit|zepto|ola|uber|rapido|"
    r"groww|zerodha|domino|mcdonald|spotify|rent|electricity|bescom|bbps|gym|"
    r"bigbasket|salary|refund|airtel|jio|landlord|maintenance|society|"
    r"mutual fund|sip|nifty|sensex|irctc|dmart|bigbasket|zepto|croma|"
    r"hospital|pharmacy|medical|salon|cultfit|makemytrip|goibibo|"
    r"cashback|reversal|recharge|postpaid|subscription|internet|broadband)",
    re.IGNORECASE,
)


def _is_p2p(description: str) -> bool:
    # Format B: UPI-ref-PERSONNAME (dash-delimited, ends with person name)
    if _P2P_DASH_RE.match(description.strip()):
        return True
    if _P2P_RE.search(description):
        return not _KNOWN_MERCHANTS_RE.search(description)
    return False


# ---------------------------------------------------------------------------
# Core categorize function
# ---------------------------------------------------------------------------

def categorize_transaction(
    description_raw: str,
    merchant_name: Optional[str],
    transaction_type: str,
    payment_method: Optional[str] = None,
) -> str:
    """
    Return a category name for a single transaction.
    Uses the priority pipeline described in the module docstring.
    Never returns None — unknown transactions return 'Other'.

    Priority order:
    1. Pattern matching on description (rules table — includes Transfers, Refunds, Salary, etc.)
    2. P2P transfer heuristic (only as fallback for unmatched UPI transfers)
    3. Credit with no recognized pattern → Salary & Income (conservative)
    4. ATM payment method
    5. Fallback → Other
    """
    desc = str(description_raw or "")
<<<<<<< HEAD
    match_text = f"{desc} {merchant_name or ''}"
=======
>>>>>>> origin/main

    # P1 — Pattern matching on description (rules table — priority-ordered)
    # The rules table includes Transfer, Refund, Salary, Groceries, etc.
    # Specific merchant patterns beat the generic P2P heuristic.
    for pattern, category in _COMPILED_RULES:
<<<<<<< HEAD
        if not pattern.search(match_text):
            continue
        if not _category_matches_transaction_type(category, transaction_type):
            continue
        return category
=======
        if pattern.search(desc):
            return category
>>>>>>> origin/main

    # P2 — P2P transfer heuristic (for unmatched UPI patterns with person names)
    # Only applies when no rule above matched.
    if _is_p2p(desc):
        return "Transfers"

<<<<<<< HEAD
    from src.cleaning.merchant_normalizer import get_category_hint
    category_hint = get_category_hint(desc)
    if category_hint and _category_matches_transaction_type(category_hint, transaction_type):
        return category_hint

=======
>>>>>>> origin/main
    # P3 — Credit with no recognized pattern → assume income (conservative)
    if transaction_type == "credit":
        return "Salary & Income"

    # P4 — ATM payment method
    if payment_method == "ATM":
        return "Cash Withdrawals"

    # Fallback
    return "Other"


def categorize_batch(rows: list) -> list:
    """
    Categorize a list of transaction dicts in-place.
    Adds/updates 'category_name' key on each row.
    Does NOT overwrite rows that already have a non-null category_name.
    Returns the mutated list.
    """
    for row in rows:
        # Skip manual overrides (category already set and flagged)
        if row.get("_manual_override"):
            continue
        row["category_name"] = categorize_transaction(
            description_raw=row.get("description_raw", ""),
            merchant_name=row.get("merchant_name"),
            transaction_type=row.get("transaction_type", "debit"),
            payment_method=row.get("payment_method"),
        )
    return rows


<<<<<<< HEAD
def get_merchant_rule_category(conn, merchant_name: Optional[str], transaction_type: str) -> Optional[str]:
    """Return the highest-priority exact merchant rule if its type is compatible."""
    if not merchant_name or not merchant_name.strip():
        return None
    row = conn.execute(
        """SELECT c.name, c.category_type
           FROM merchant_rules mr
           JOIN categories c ON c.category_id = mr.category_id
           WHERE mr.is_active = 1
             AND lower(trim(mr.merchant_name)) = lower(trim(?))
           ORDER BY mr.priority ASC, mr.rule_id ASC
           LIMIT 1""",
        (merchant_name,),
    ).fetchone()
    if row is None:
        return None

    category_type = row["category_type"]
    if category_type == "transfer":
        return row["name"]
    if category_type == "income" and transaction_type == "credit":
        return row["name"]
    if category_type in ("expense", "other") and transaction_type == "debit":
        return row["name"]
    return None


=======
>>>>>>> origin/main
def apply_categories_to_db(conn, user_id: Optional[str] = None) -> dict:
    """
    Categorize transactions in the database using the rule engine.
    If user_id is provided, only process that user's transactions.

    Skip logic (BUG-005 fix):
    - Transactions where is_manual_override = 1 are ALWAYS skipped — the user
      explicitly set the category and their choice must be preserved.
    - Transactions where is_manual_override = 0 but category_id is already set
      ARE re-categorized so that updated rules can take effect on existing data.
      This is the key correction from the previous implementation which skipped
      all already-categorized transactions regardless of override status.

    Returns {'updated': int, 'skipped_manual': int, 'other_count': int}
    """
    if user_id:
        rows = conn.execute(
            """SELECT transaction_id, description_raw, merchant_name,
                      transaction_type, payment_method, category_id,
                      is_manual_override
               FROM transactions
               WHERE user_id = ?""",
            (user_id,),
        ).fetchall()
    else:
        rows = conn.execute(
            """SELECT transaction_id, description_raw, merchant_name,
                      transaction_type, payment_method, category_id,
                      is_manual_override
               FROM transactions"""
        ).fetchall()

    # Build category name → id map
    cat_map = {
        row[0]: row[1]
        for row in conn.execute("SELECT name, category_id FROM categories").fetchall()
    }

    updated = 0
    skipped_manual = 0
    other_count = 0

    with conn:
        for row in rows:
            txn_id = row["transaction_id"]

            # Skip only if the user has manually overridden the category.
            # Auto-categorized rows (is_manual_override=0) are always re-evaluated
            # so rule updates propagate to existing transactions.
            if row["is_manual_override"]:
                skipped_manual += 1
                continue

<<<<<<< HEAD
            cat_name = get_merchant_rule_category(
                conn, row["merchant_name"], row["transaction_type"]
            )
            if cat_name is None:
                cat_name = categorize_transaction(
                    description_raw=row["description_raw"],
                    merchant_name=row["merchant_name"],
                    transaction_type=row["transaction_type"],
                    payment_method=row["payment_method"],
                )
=======
            cat_name = categorize_transaction(
                description_raw=row["description_raw"],
                merchant_name=row["merchant_name"],
                transaction_type=row["transaction_type"],
                payment_method=row["payment_method"],
            )
>>>>>>> origin/main
            cat_id = cat_map.get(cat_name, cat_map.get("Other"))

            if cat_name == "Other":
                other_count += 1

            conn.execute(
                "UPDATE transactions SET category_id = ? WHERE transaction_id = ?",
                (cat_id, txn_id),
            )
            updated += 1

    return {"updated": updated, "skipped_manual": skipped_manual, "other_count": other_count}


def is_income(category_name: str) -> bool:
    """Return True if the category represents income."""
    return category_name in _INCOME_CATEGORIES


def is_transfer(category_name: str) -> bool:
    """Return True if the category represents an internal transfer (exclude from totals)."""
    return category_name in _TRANSFER_CATEGORIES


def is_expense(category_name: str) -> bool:
    """Return True if the category represents an expense (not income, not transfer)."""
    return not is_income(category_name) and not is_transfer(category_name)
