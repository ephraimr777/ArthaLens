"""ML-assisted categorization: suggestions only. Humans confirm via the PATCH endpoint."""
import json
import sqlite3
from functools import lru_cache
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.deps import current_user_id, get_db
from src.categorization.categorizer import categorize_transaction, get_merchant_rule_category
from src.ml.model import MODEL_PATH, MLCategorizer

router = APIRouter(prefix="/api/ml", tags=["ml"])

CONFIDENCE_THRESHOLD = 0.60


@lru_cache(maxsize=1)
def _model() -> MLCategorizer:
    if not MODEL_PATH.exists():
        raise FileNotFoundError(MODEL_PATH)
    return MLCategorizer.load()


def get_model() -> MLCategorizer:
    try:
        return _model()
    except FileNotFoundError:
        raise HTTPException(503, "Model not trained. Run: python -m scripts.train_ml")


def _suggest(
    model: MLCategorizer,
    desc: str,
    txn_type: str,
    merchant_name: Optional[str] = None,
    conn: Optional[sqlite3.Connection] = None,
):
    rule = (
        get_merchant_rule_category(conn, merchant_name, txn_type)
        if conn is not None
        else None
    )
    if rule is None:
        rule = categorize_transaction(desc, merchant_name, txn_type)
    top = model.predict_proba([desc], top_k=3)[0] if txn_type == "debit" else []
    return {
        "rule_category": rule,
        "ml_top3": [{"category": c, "probability": round(p, 4)} for c, p in top],
        "confident": bool(top and top[0][1] >= CONFIDENCE_THRESHOLD),
    }


@router.get("/model")
def model_info(_: str = Depends(current_user_id), model: MLCategorizer = Depends(get_model)):
    metrics_path = MODEL_PATH.parent / "metrics.json"
    metrics = json.loads(metrics_path.read_text()) if metrics_path.exists() else {}
    return {"meta": model.meta, "evaluation": metrics.get("evaluation", {}),
            "confidence_threshold": CONFIDENCE_THRESHOLD,
            "evaluation_data_source": "synthetic held-out brand benchmark; not production accuracy"}


@router.get("/transactions/{transaction_id}/suggestions")
def suggestions(
    transaction_id: int,
    user_id: str = Depends(current_user_id),
    conn: sqlite3.Connection = Depends(get_db),
    model: MLCategorizer = Depends(get_model),
):
    row = conn.execute(
        """SELECT description_raw, merchant_name, transaction_type
           FROM transactions WHERE transaction_id=? AND user_id=?""",
        (transaction_id, user_id),
    ).fetchone()
    if not row:
        raise HTTPException(404, "Transaction not found")
    return {
        "transaction_id": transaction_id,
        **_suggest(
            model, row["description_raw"], row["transaction_type"], row["merchant_name"], conn
        ),
    }


@router.get("/review-queue")
def review_queue(
    limit: int = Query(25, ge=1, le=100),
    user_id: str = Depends(current_user_id),
    conn: sqlite3.Connection = Depends(get_db),
    model: MLCategorizer = Depends(get_model),
):
    """Debit transactions the rules left as 'Other', with ML suggestions for human review."""
    rows = conn.execute(
        """SELECT t.transaction_id, t.transaction_date, t.description_raw, t.merchant_name,
                  t.amount, t.transaction_type
           FROM transactions t JOIN categories c ON c.category_id = t.category_id
           WHERE t.user_id=? AND c.name='Other' AND t.is_manual_override=0 AND t.transaction_type='debit'
           ORDER BY t.amount DESC LIMIT ?""",
        (user_id, limit),
    ).fetchall()
    return [
        {"transaction_id": r["transaction_id"], "date": r["transaction_date"],
         "description": r["description_raw"], "amount": r["amount"],
         **_suggest(
             model, r["description_raw"], r["transaction_type"], r["merchant_name"], conn
         )}
        for r in rows
    ]
