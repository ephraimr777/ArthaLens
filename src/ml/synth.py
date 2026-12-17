"""Generate realistic noisy UPI/POS/NEFT narrations from the brand lexicon."""
import random
import re

CITIES = ["BLR", "BANGALORE", "MUM", "DEL", "HYD", "CHN", "PUNE", "KOL", ""]
SUFFIXES = ["", "", "", " PVT LTD", " INDIA", " LTD", " TECHNOLOGIES", " STORE"]
BANKS = ["paytm", "okhdfcbank", "okicici", "oksbi", "ybl", "axl"]


def _brand_variants(brand: str, rng: random.Random) -> str:
    b = brand.upper()
    r = rng.random()
    if r < 0.35:
        b = b.replace(" ", "")
    elif r < 0.45:
        b = b.replace(" ", "_")
    if rng.random() < 0.15 and len(b) > 8:           # truncated narrations are common
        b = b[: rng.randint(6, len(b) - 1)]
    return b


def make_narration(brand: str, rng: random.Random) -> str:
    b = _brand_variants(brand, rng) + rng.choice(SUFFIXES)
    ref6, ref4 = rng.randint(100000, 999999), rng.randint(1000, 9999)
    city = rng.choice(CITIES)
    templates = [
        lambda: f"PHONEPE*{b}",
        lambda: f"PAYTM*{b}",
        lambda: f"GPAY*{b}",
        lambda: f"BHIM*{b}{city}",
        lambda: f"UPI/{ref6}/{b}/{rng.choice(BANKS)}",
        lambda: f"UPI-{b}-{ref6}",
        lambda: f"POS {ref4} {b} {city}".strip(),
        lambda: f"{b}*ORDER{ref6}",
        lambda: f"{b} {city}".strip(),
        lambda: f"NEFT-{b}-{ref6}",
        lambda: f"IMPS/{ref6}/{b}",
        lambda: f"{b}",
    ]
    return rng.choice(templates)()


def make_dataset(lexicon: dict, per_brand: int, seed: int, brands_allowed=None):
    """Return (texts, labels, brands). `brands_allowed` restricts to a set of brands."""
    rng = random.Random(seed)
    X, y, g = [], [], []
    for cat, brands in lexicon.items():
        for brand in brands:
            if brands_allowed is not None and brand not in brands_allowed:
                continue
            for _ in range(per_brand):
                X.append(make_narration(brand, rng))
                y.append(cat)
                g.append(brand)
    return X, y, g
