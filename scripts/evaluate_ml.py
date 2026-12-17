"""
Brand-held-out evaluation: ML vs the existing regex rules.

Every test narration belongs to a brand the model never saw in training, so this
measures generalisation to unseen merchants. Data is synthetic (see src/ml/lexicon.py);
treat numbers as a controlled benchmark, not production accuracy.

Run:  python -m scripts.evaluate_ml
"""
import json
import sys
from pathlib import Path

import numpy as np
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import GroupKFold

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.categorization.categorizer import categorize_transaction  # noqa: E402
from src.ml.lexicon import BRANDS  # noqa: E402
from src.ml.model import MLCategorizer  # noqa: E402
from src.ml.synth import make_dataset  # noqa: E402

THRESHOLD = 0.60


def main(per_brand: int = 25, folds: int = 5, seed: int = 7) -> dict:
    X, y, g = make_dataset(BRANDS, per_brand, seed)
    X, y, g = np.array(X, dtype=object), np.array(y), np.array(g)
    ml_pred, ml_conf, rule_pred, truth = [], [], [], []

    for tr, te in GroupKFold(n_splits=folds).split(X, y, g):
        model = MLCategorizer.train(list(X[tr]), list(y[tr]))
        for text, top in zip(X[te], model.predict_proba(list(X[te]), top_k=1)):
            ml_pred.append(top[0][0])
            ml_conf.append(top[0][1])
        rule_pred += [categorize_transaction(t, None, "debit", "ATM" if "ATM" in t.upper() or "CASH WDL" in t.upper() else None)
                      for t in X[te]]
        truth += list(y[te])

    truth, ml_pred, rule_pred = np.array(truth), np.array(ml_pred), np.array(rule_pred)
    ml_conf = np.array(ml_conf)
    confident = ml_conf >= THRESHOLD
    res = {
        "n_test_narrations": int(len(truth)),
        "n_brands": int(len(set(g))),
        "protocol": f"{folds}-fold GroupKFold by brand (test brands never seen in training)",
        "rules": {
            "accuracy": round(float(accuracy_score(truth, rule_pred)), 4),
            "macro_f1": round(float(f1_score(truth, rule_pred, average="macro")), 4),
            "fell_through_to_Other": round(float((rule_pred == "Other").mean()), 4),
        },
        "ml": {
            "accuracy": round(float(accuracy_score(truth, ml_pred)), 4),
            "macro_f1": round(float(f1_score(truth, ml_pred, average="macro")), 4),
        },
        "ml_with_abstention": {
            "threshold": THRESHOLD,
            "coverage": round(float(confident.mean()), 4),
            "accuracy_on_covered": round(float(accuracy_score(truth[confident], ml_pred[confident])), 4),
        },
        "hybrid_rules_then_ml": {},
    }
    # Hybrid: trust a rule hit, otherwise use ML when confident (the production strategy)
    hybrid = np.where(rule_pred != "Other", rule_pred, np.where(confident, ml_pred, "Other"))
    res["hybrid_rules_then_ml"] = {
        "accuracy": round(float(accuracy_score(truth, hybrid)), 4),
        "macro_f1": round(float(f1_score(truth, hybrid, average="macro")), 4),
        "left_as_Other": round(float((hybrid == "Other").mean()), 4),
    }
    print(json.dumps(res, indent=2))
    return res


if __name__ == "__main__":
    main()
