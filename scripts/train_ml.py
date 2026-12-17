"""
Train the production categorizer and write models/categorizer.joblib + models/metrics.json.

Training data = synthetic brand narrations (weight 1)
              + optional real user corrections from a database (weight 5; ground truth).

Run:  python -m scripts.train_ml [--db path/to/arthalens.db]
"""
import argparse
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scripts.evaluate_ml import main as evaluate  # noqa: E402
from src.ml.lexicon import BRANDS  # noqa: E402
from src.ml.model import MLCategorizer, MODEL_PATH  # noqa: E402
from src.ml.synth import make_dataset  # noqa: E402

CORRECTION_WEIGHT = 5.0


def load_corrections(db_path: str):
    conn = sqlite3.connect(db_path)
    rows = conn.execute(
        """SELECT t.description_raw, c.name FROM transactions t
           JOIN categories c ON c.category_id = t.category_id
           WHERE t.is_manual_override = 1 AND t.transaction_type = 'debit'
             AND c.name IN ({})""".format(",".join("?" * len(BRANDS))),
        list(BRANDS),
    ).fetchall()
    conn.close()
    return [r[0] for r in rows], [r[1] for r in rows]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", help="include manual corrections from this SQLite DB")
    ap.add_argument("--skip-eval", action="store_true")
    args = ap.parse_args()

    X, y, _ = make_dataset(BRANDS, per_brand=25, seed=7)
    w = [1.0] * len(X)
    n_real = 0
    if args.db:
        cx, cy = load_corrections(args.db)
        X += cx; y += cy; w += [CORRECTION_WEIGHT] * len(cx); n_real = len(cx)

    metrics = {} if args.skip_eval else evaluate()
    meta = {
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "n_synthetic": len(X) - n_real, "n_real_corrections": n_real,
        "classes": sorted(set(y)), "scope": "debit transactions only",
    }
    model = MLCategorizer.train(X, y, sample_weight=w, meta=meta)
    model.save()
    Path(MODEL_PATH.parent / "metrics.json").write_text(json.dumps({"meta": meta, "evaluation": metrics}, indent=2))
    print(f"saved {MODEL_PATH}")


if __name__ == "__main__":
    main()
