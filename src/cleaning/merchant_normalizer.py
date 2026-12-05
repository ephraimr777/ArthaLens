"""
ARTHALENS — Merchant normalization.

Extracts a canonical merchant name from a raw transaction description
using ordered regex patterns.

Design rules
------------
1. Rules are applied in priority order (lowest number = highest priority).
2. The first matching rule wins.
3. If no rule matches, merchant_name is set to the cleaned description
   ONLY if it is short enough and looks like a business name.
   Otherwise merchant_name remains None (Unknown).
4. P2P transfers (person-to-person) are NOT assigned a merchant name.
   They receive the category 'Transfers'.
5. Rules must be maintainable — each entry has a comment.
6. Never invent a merchant identity for an ambiguous description.

Rule entry format:
  (regex_pattern, canonical_merchant_name, payment_method_hint_or_None)
"""

import re
from typing import Optional

# ---------------------------------------------------------------------------
# Rule table
# (pattern, merchant_name, category_hint)
# category_hint is an advisory — the actual category engine has final say.
# ---------------------------------------------------------------------------

_MERCHANT_RULES = [
    # --- Groceries / Quick Commerce ---
    (r"\bBLINKIT\b",          "Blinkit",            "Groceries"),
    (r"\bZEPTO\b",            "Zepto",              "Groceries"),
    (r"\bBIGBASKET\b",        "BigBasket",          "Groceries"),
    (r"\bGROFERS\b",          "Grofers",            "Groceries"),
    (r"\bD[\s\-]?MART\b",     "DMart",              "Groceries"),
    (r"\bSWIGGY\s*INSTAMART\b","Swiggy Instamart",  "Groceries"),
    (r"\bMILK\s*BASKET\b",    "MilkBasket",         "Groceries"),
    (r"\bJIOMART\b",          "JioMart",            "Groceries"),
    (r"\bNATURE[\s]?S\s*BASKET\b", "Nature's Basket", "Groceries"),
    (r"\bSPENCER\b",          "Spencer's",          "Groceries"),
    (r"\bRELIANCE\s*FRESH\b", "Reliance Fresh",     "Groceries"),
    (r"\bSUPER\s*MART\b",     "Supermart",          "Groceries"),

    # --- Food & Dining ---
    (r"\bSWIGGY\b",           "Swiggy",             "Food & Dining"),
    (r"\bZOMATO\b",           "Zomato",             "Food & Dining"),
    (r"\bDOMINO[\s\']?S\b",   "Domino's",           "Food & Dining"),
    (r"\bMCDONALD[\s\']?S\b", "McDonald's",         "Food & Dining"),
    (r"\bBURGER\s*KING\b",    "Burger King",        "Food & Dining"),
    (r"\bKFC\b",              "KFC",                "Food & Dining"),
    (r"\bPIZZA\s*HUT\b",      "Pizza Hut",          "Food & Dining"),
    (r"\bSUBWAY\b",           "Subway",             "Food & Dining"),
    (r"\bSTARBUCKS\b",        "Starbucks",          "Food & Dining"),
    (r"\bCCD\b|CAFE\s*COFFEE\s*DAY","Cafe Coffee Day", "Food & Dining"),
    (r"\bBBQ\s*NATION\b",     "BBQ Nation",         "Food & Dining"),
    (r"\bFASS\s*OS\b",        "Faasos",             "Food & Dining"),
    (r"\bFRESSHO\b",          "Fresshio",           "Food & Dining"),

    # --- Transportation ---
    (r"\bOLA\b",              "Ola",                "Transportation"),
    (r"\bUBER\b",             "Uber",               "Transportation"),
    (r"\bRAPIIDO\b|\bRAPIIDO\b|\bRAPIDO\b", "Rapido", "Transportation"),
    (r"\bYULU\b",             "Yulu",               "Transportation"),
    (r"\bBLUE\s*DART\b",      "Blue Dart",          "Transportation"),
    (r"\bINDIAN\s*RAILWAYS\b|\bIRCTC\b", "IRCTC",   "Travel"),
    (r"\bPETROL\b|\bFUEL\b|\bHP\s*PETROL\b|\bINDIAN\s*OIL\b|\bBHARAT\s*PETROL\b",
                               "Fuel",               "Transportation"),

    # --- Utilities ---
    (r"\bBESCOM\b",           "BESCOM",             "Utilities"),
    (r"\bBSES\b",             "BSES",               "Utilities"),
    (r"\bTATA\s*POWER\b",     "Tata Power",         "Utilities"),
    (r"\bADANI\s*ELECTRICITY\b", "Adani Electricity","Utilities"),
    (r"\bMSEB\b|\bMSEDCL\b",  "MSEDCL",             "Utilities"),
    (r"\bBBPS\b.*\bELECTRICITY\b", "Electricity Bill", "Utilities"),
    (r"\bBBPS\b.*\bWATER\b",  "Water Bill",         "Utilities"),
    (r"\bBBPS\b.*\bGAS\b",    "Gas Bill",           "Utilities"),
    (r"\bBBPS\b",             "BBPS Bill Payment",  "Utilities"),
    (r"\bAIRTEL\b",           "Airtel",             "Utilities"),
    (r"\bJIO\b",              "Jio",                "Utilities"),
    (r"\bVI\b|\bVODAFONE\b|\bIDEA\b", "Vi",         "Utilities"),
    (r"\bBSNL\b",             "BSNL",               "Utilities"),
    (r"\bACT\s*FIBERNET\b",   "ACT Fibernet",       "Utilities"),
    (r"\bHATHWAY\b",          "Hathway",            "Utilities"),

    # --- Shopping ---
    (r"\bFLIPKART\b",         "Flipkart",           "Shopping"),
    (r"\bAMAZON\b",           "Amazon",             "Shopping"),
    (r"\bMYNTRA\b",           "Myntra",             "Shopping"),
    (r"\bAJIO\b",             "AJIO",               "Shopping"),
    (r"\bNYKAA\b",            "Nykaa",              "Shopping"),
    (r"\bMEESHO\b",           "Meesho",             "Shopping"),
    (r"\bSNAPDEAL\b",         "Snapdeal",           "Shopping"),
    (r"\bICICI\s*DIRECT\b",   "ICICI Direct",       "Investments"),
    (r"\bPUMA\b",             "Puma",               "Shopping"),
    (r"\bADIDAS\b",           "Adidas",             "Shopping"),
    (r"\bNIKE\b",             "Nike",               "Shopping"),
    (r"\bH&M\b",              "H&M",                "Shopping"),
    (r"\bZARA\b",             "Zara",               "Shopping"),
    (r"\bWESTSIDE\b",         "Westside",           "Shopping"),
    (r"\bMAX\s*FASHION\b",    "Max Fashion",        "Shopping"),
    (r"\bPANTALOONS\b",       "Pantaloons",         "Shopping"),

    # --- Subscriptions / Streaming ---
    (r"\bNETFLIX\b",          "Netflix",            "Subscriptions"),
    (r"\bSPOTIFY\b",          "Spotify",            "Subscriptions"),
    (r"\bPRIME\s*VIDEO\b|\bAMAZON\s*PRIME\b", "Amazon Prime", "Subscriptions"),
    (r"\bHOTSTAR\b|\bDISNEY[\+\s]?HOTSTAR\b", "Disney+ Hotstar", "Subscriptions"),
    (r"\bSONYLIV\b",          "SonyLIV",            "Subscriptions"),
    (r"\bZEE5\b",             "ZEE5",               "Subscriptions"),
    (r"\bYOUTUBE\s*PREMIUM\b","YouTube Premium",   "Subscriptions"),
    (r"\bGOOGLE\s*ONE\b",     "Google One",         "Subscriptions"),
    (r"\bAPPLE\s*ONE\b",      "Apple One",          "Subscriptions"),

    # --- Investments ---
    (r"\bGROWW\b",            "Groww",              "Investments"),
    (r"\bZERODHA\b",          "Zerodha",            "Investments"),
    (r"\bUPSTOX\b",           "Upstox",             "Investments"),
    (r"\bCOIN\b",             "Coin by Zerodha",    "Investments"),
    (r"\bSIP\b",              "SIP",                "Investments"),
    (r"\bMUTUAL\s*FUND\b",   "Mutual Fund",        "Investments"),
    (r"\bNIFTY\b",            "Nifty Index",        "Investments"),
    (r"\bSENSEX\b",           "Sensex",             "Investments"),
    (r"\bPAYTM\s*MONEY\b",    "Paytm Money",        "Investments"),

    # --- Healthcare ---
    (r"\bAPOLLO\s*PHARMACY\b|\bAPOLLO\b", "Apollo Pharmacy", "Healthcare"),
    (r"\b1MG\b|\bONE\s*MG\b", "1mg",               "Healthcare"),
    (r"\bMEDPLUS\b",          "MedPlus",            "Healthcare"),
    (r"\bNETMEDS\b",          "Netmeds",            "Healthcare"),
    (r"\bPHARMEASY\b",        "PharmEasy",          "Healthcare"),
    (r"\bPRACTO\b",           "Practo",             "Healthcare"),
    (r"\bCULTFIT\b|\bCURE\.FIT\b", "Cult.fit",      "Personal Care"),

    # --- Travel ---
    (r"\bMAKEMYTRIP\b",       "MakeMyTrip",         "Travel"),
    (r"\bGOIBIBO\b",          "Goibibo",            "Travel"),
    (r"\bYATRA\b",            "Yatra",              "Travel"),
    (r"\bCLEARTRIP\b",        "Cleartrip",          "Travel"),
    (r"\bAIR\s*INDIA\b",      "Air India",          "Travel"),
    (r"\bINDIGO\b",           "IndiGo",             "Travel"),
    (r"\bSPICEJET\b",         "SpiceJet",           "Travel"),
    (r"\bVISTARA\b",          "Vistara",            "Travel"),
    (r"\bOYO\b",              "OYO",                "Travel"),
    (r"\bAIRBNB\b",           "Airbnb",             "Travel"),

    # --- Education ---
    (r"\bBYJUS\b|\bBYJU[\']S\b", "Byju's",          "Education"),
    (r"\bUNACADEMY\b",        "Unacademy",          "Education"),
    (r"\bCOURSERA\b",         "Coursera",           "Education"),
    (r"\bUDEMY\b",            "Udemy",              "Education"),
    (r"\bWHITEHAT\b",         "WhiteHat Jr",        "Education"),

    # --- Personal Care ---
    (r"\bGYM\b",              "Gym",                "Personal Care"),
    (r"\bYOGA\b",             "Yoga",               "Personal Care"),
    (r"\bSALON\b|\bSPY\b",    "Salon",              "Personal Care"),
    (r"\bURBAN\s*CLAP\b|\bURBAN\s*COMPANY\b", "Urban Company", "Personal Care"),

    # --- Housing ---
    (r"\bRENT\b",             "Rent",               "Housing & Rent"),
    (r"\bMAINTENANCE\b",      "Maintenance",        "Housing & Rent"),
    (r"\bSOCIETY\b",          "Society Fee",        "Housing & Rent"),

    # --- Cash Withdrawal ---
    (r"\bATM\b",              "ATM Withdrawal",     "Cash Withdrawals"),

    # --- Salary ---
    (r"\bSALARY\b|\bPAYROLL\b", "Salary",           "Salary & Income"),
    (r"\bFREELANCE\b",        "Freelance Income",   "Salary & Income"),
    (r"\bDIVIDEND\b",         "Dividend",           "Salary & Income"),

    # --- Refunds ---
    (r"\bREFUND\b|\bREVERSAL\b|\bCASHBACK\b", "Refund/Cashback", "Refunds"),

    # --- Gateway-prefixed merchants (PAYTM*X, PHONEPE*X, GPAY*X, BHIM*X) ---
    # Pattern: (GATEWAY)*(MERCHANT) or (GATEWAY)*(MERCHANT)(CITYSUFFIX)
    # e.g. GPAY*SWIGGY, BHIM*SWIGGYBLR, PAYTM*MCDONALDSBLR
    # City suffixes (BLR, MUM, DEL, HYD, CHN, etc.) are ignored — we match the merchant root.
    (r"(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\*OLA\w*",          "Ola",             "Transportation"),
    (r"(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\*UBER\w*",         "Uber",            "Transportation"),
    (r"(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\*RAPIDO\w*",       "Rapido",          "Transportation"),
    (r"(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\*SWIGGY\w*",       "Swiggy",          "Food & Dining"),
    (r"(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\*ZOMATO\w*",       "Zomato",          "Food & Dining"),
    (r"(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\*DOMINO\w*",       "Domino's",        "Food & Dining"),
    (r"(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\*MCDONALD\w*",     "McDonald's",      "Food & Dining"),
    (r"(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\*PIZZA\w*",        "Pizza Hut",       "Food & Dining"),
    (r"(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\*KFC\w*",          "KFC",             "Food & Dining"),
    (r"(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\*BLINKIT\w*",      "Blinkit",         "Groceries"),
    (r"(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\*ZEPTO\w*",        "Zepto",           "Groceries"),
    (r"(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\*BIGBASKET\w*",    "BigBasket",       "Groceries"),
    (r"(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\*DMART\w*",        "DMart",           "Groceries"),
    (r"(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\*AMAZON\w*",       "Amazon",          "Shopping"),
    (r"(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\*FLIPKART\w*",     "Flipkart",        "Shopping"),
    (r"(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\*MYNTRA\w*",       "Myntra",          "Shopping"),
    (r"(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\*CROMA\w*",        "Croma",           "Shopping"),
    (r"(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\*INTERNET\w*",     "Internet Bill",   "Utilities"),
    (r"(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\*MOBILERECHARGE\w*","Mobile Recharge", "Utilities"),
    (r"(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\*AIRTEL\w*",       "Airtel",          "Utilities"),
    (r"(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\*JIO\w*",          "Jio",             "Utilities"),
    (r"(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\*BESCOM\w*",       "BESCOM",          "Utilities"),
    (r"(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\*NETF\w*",         "Netflix",         "Subscriptions"),
    (r"(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\*SPOTIFY\w*",      "Spotify",         "Subscriptions"),
    (r"(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\*HOTSTAR\w*",      "Disney+ Hotstar", "Subscriptions"),
    (r"(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\*GROWW\w*",        "Groww",           "Investments"),
    (r"(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\*ZERODHA\w*",      "Zerodha",         "Investments"),
    (r"(?:PAYTM|PHONEPE|GPAY|BHIM|BHARATPE)\*GYM\w*",          "Gym",             "Personal Care"),

    # UPI-slash-MERCHANT format (UPI/621427/MCDONALDS/oksbi)
    # These are merchant payments — NOT person-to-person
    (r"UPI/\d+/OLA\w*/",                "Ola",           "Transportation"),
    (r"UPI/\d+/UBER\w*/",               "Uber",          "Transportation"),
    (r"UPI/\d+/RAPIDO\w*/",             "Rapido",        "Transportation"),
    (r"UPI/\d+/SWIGGY\w*/",             "Swiggy",        "Food & Dining"),
    (r"UPI/\d+/ZOMATO\w*/",             "Zomato",        "Food & Dining"),
    (r"UPI/\d+/DOMINO\w*/",             "Domino's",      "Food & Dining"),
    (r"UPI/\d+/MCDONALD\w*/",           "McDonald's",    "Food & Dining"),
    (r"UPI/\d+/KFC\w*/",                "KFC",           "Food & Dining"),
    (r"UPI/\d+/BLINKIT\w*/",            "Blinkit",       "Groceries"),
    (r"UPI/\d+/ZEPTO\w*/",              "Zepto",         "Groceries"),
    (r"UPI/\d+/BIGBASKET\w*/",          "BigBasket",     "Groceries"),
    (r"UPI/\d+/DMART\w*/",              "DMart",         "Groceries"),
    (r"UPI/\d+/NETFLIX\w*/",            "Netflix",       "Subscriptions"),
    (r"UPI/\d+/SPOTIFY\w*/",            "Spotify",       "Subscriptions"),
    (r"UPI/\d+/GROWW\w*/",              "Groww",         "Investments"),
    (r"UPI/\d+/AMAZON\w*/",             "Amazon",        "Shopping"),
    (r"UPI/\d+/FLIPKART\w*/",           "Flipkart",      "Shopping"),

    # UPI-dash-MERCHANT format (UPI-OLA-887890, UPI-MCDONALDS-445795)
    (r"UPI[-]OLA[-]\d+",                "Ola",           "Transportation"),
    (r"UPI[-]UBER[-]\d+",               "Uber",          "Transportation"),
    (r"UPI[-]RAPIDO[-]\d+",             "Rapido",        "Transportation"),
    (r"UPI[-]SWIGGY[-]\d+",             "Swiggy",        "Food & Dining"),
    (r"UPI[-]ZOMATO[-]\d+",             "Zomato",        "Food & Dining"),
    (r"UPI[-]DOMINO\w*[-]\d+",          "Domino's",      "Food & Dining"),
    (r"UPI[-]MCDONALD\w*[-]\d+",        "McDonald's",    "Food & Dining"),
    (r"UPI[-]BLINKIT[-]\d+",            "Blinkit",       "Groceries"),
    (r"UPI[-]ZEPTO[-]\d+",              "Zepto",         "Groceries"),
    (r"UPI[-]BIGBASKET[-]\d+",          "BigBasket",     "Groceries"),
    (r"UPI[-]NETFLIX[-]\d+",            "Netflix",       "Subscriptions"),
    (r"UPI[-]SPOTIFY[-]\d+",            "Spotify",       "Subscriptions"),
    (r"UPI[-]GROWW[-]\d+",              "Groww",         "Investments"),
    (r"UPI[-]INTERNET[-]\d+",           "Internet Bill", "Utilities"),

    # MERCHANT*ORDER format (MCDONALDS*ORDER181322, AMAZON*ORDER...)
    (r"MCDONALDS\*ORDER\w*",            "McDonald's",    "Food & Dining"),
    (r"AMAZON\*ORDER\w*",               "Amazon",        "Shopping"),
    (r"FLIPKART\*ORDER\w*",             "Flipkart",      "Shopping"),
    (r"UBER\*ORDER\w*",                 "Uber",          "Transportation"),
    (r"SWIGGY\*ORDER\w*",               "Swiggy",        "Food & Dining"),

    # MOBILE RECHARGE / RECHARGE standalone
    (r"\bMOBILE\s*RECHARGE\b",          "Mobile Recharge","Utilities"),
    (r"\bMOBILERECHARGE\b",             "Mobile Recharge","Utilities"),
    (r"\bRECHARGE\b",                   "Mobile Recharge","Utilities"),

    # CROMA standalone (not gateway-prefixed)
    (r"\bCROMA\b",                      "Croma",         "Shopping"),

    # Internet / broadband standalone
    (r"\bINTERNET\b",                   "Internet Bill", "Utilities"),
    (r"\bBROADBAND\b",                  "Broadband",     "Utilities"),
]

# Compile all patterns
_COMPILED_RULES = [
    (re.compile(pat, re.IGNORECASE), merchant, category)
    for pat, merchant, category in _MERCHANT_RULES
]

# P2P transfer detection: UPI descriptions often contain person names.
# Two formats found in the sample data:
#   Format A: UPI/423819271/LANDLORD/RENT   (slash-delimited with known merchant → NOT P2P)
#   Format B: UPI-130483-NEHA GUPTA         (dash-delimited with person name → P2P)
#   Format C: IMPS/P2A/651206/Amit Verma    (IMPS person-to-account)
_P2P_PATTERNS = [
    re.compile(r"UPI/\d+/[A-Z ]+/", re.IGNORECASE),     # Format A: UPI/REF/NAME/bank
    re.compile(r"UPI[-]\d+[-][A-Z][A-Z ]{2,}", re.IGNORECASE),  # Format B: UPI-ref-PersonName
    re.compile(r"IMPS/P2A/\d+/", re.IGNORECASE),
    re.compile(r"\bP2P\b", re.IGNORECASE),
]


# Comprehensive known-merchant keyword set used by _is_p2p_transfer.
# A UPI/IMPS description that matches a P2P pattern is NOT classified as P2P
# when it contains any of these merchant keywords.
_KNOWN_MERCHANT_KEYWORDS = {
    "swiggy", "zomato", "netflix", "amazon", "flipkart",
    "blinkit", "zepto", "ola", "uber", "rapido", "groww",
    "zerodha", "domino", "mcdonald", "mcdonalds", "spotify", "rent",
    "electricity", "bescom", "bbps", "gym", "bigbasket",
    "dmart", "d-mart", "croma", "myntra", "ajio", "nykaa",
    "irctc", "salary", "refund", "cashback", "reversal",
    "airtel", "jio", "vodafone", "bsnl", "recharge", "internet",
    "broadband", "subscription", "memberships",
    "hotel", "oyo", "makemytrip", "goibibo",
    "apollo", "1mg", "netmeds", "pharmacy",
    "flipkart", "meesho", "snapdeal",
    "paytm money", "upstox", "zerodha",
    "cultfit", "cult.fit", "urban company", "salon",
    "byju", "unacademy", "coursera", "udemy",
    "yatra", "cleartrip", "indigo", "spicejet",
}


def _is_p2p_transfer(description: str) -> bool:
    """Return True if description looks like a person-to-person UPI transfer."""
    desc_lower = description.lower()
    for pat in _P2P_PATTERNS:
        if pat.search(description):
            # Not P2P if any known merchant keyword is present
            if any(kw in desc_lower for kw in _KNOWN_MERCHANT_KEYWORDS):
                return False
            return True
    return False


def normalize_merchant(description: str) -> Optional[str]:
    """
    Return a canonical merchant name for the description, or None if unknown/P2P.

    Rules are applied in order; first match wins.
    P2P transfers explicitly return None (they are Transfers, not merchants).
    """
    if not description or str(description).strip() in ("", "nan", "None"):
        return None

    # P2P check: don't assign a merchant name
    if _is_p2p_transfer(description):
        return None

    for pattern, merchant, _category in _COMPILED_RULES:
        if pattern.search(description):
            return merchant

    return None


def get_category_hint(description: str) -> Optional[str]:
    """
    Return the category hint from the first matching merchant rule.
    Used by the categorizer as a fallback signal.
    """
    if not description:
        return None
    for pattern, _merchant, category in _COMPILED_RULES:
        if pattern.search(description):
            return category
    return None


def get_all_rules() -> list:
    """Return the full rule list as (pattern_str, merchant, category) tuples."""
    return [(pat, merchant, cat) for pat, merchant, cat in _MERCHANT_RULES]
