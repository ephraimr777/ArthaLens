import sqlite3
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.deps import current_user_id, get_db
from backend.schemas import CategoryChangeIn
from src.categorization.manual_correction import apply_manual_correction, ensure_correction_schema

router = APIRouter(prefix="/api", tags=["transactions"])


@router.get("/categories")
def list_categories(_: str = Depends(current_user_id), conn: sqlite3.Connection = Depends(get_db)):
    rows = conn.execute("SELECT name, category_type FROM categories ORDER BY name").fetchall()
    return [dict(r) for r in rows]


@router.get("/transactions")
def list_transactions(
    q: Optional[str] = Query(None, max_length=100, description="Search merchant/description"),
    category: Optional[str] = None,
    txn_type: Optional[str] = Query(None, pattern="^(debit|credit)$"),
    start: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    end: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    user_id: str = Depends(current_user_id),
    conn: sqlite3.Connection = Depends(get_db),
):
    where, params = ["t.user_id = ?"], [user_id]
    if q:
        where.append("(t.description_raw LIKE ? OR t.merchant_name LIKE ?)")
        params += [f"%{q}%", f"%{q}%"]
    if category:
        where.append("c.name = ?")
        params.append(category)
    if txn_type:
        where.append("t.transaction_type = ?")
        params.append(txn_type)
    if start:
        where.append("t.transaction_date >= ?")
        params.append(start)
    if end:
        where.append("t.transaction_date <= ?")
        params.append(end)
    clause = " AND ".join(where)
    base = f"FROM transactions t LEFT JOIN categories c ON t.category_id = c.category_id WHERE {clause}"
    total = conn.execute(f"SELECT COUNT(*) {base}", params).fetchone()[0]
    rows = conn.execute(
        f"""SELECT t.transaction_id, t.transaction_date, t.description_raw, t.merchant_name,
                   t.amount, t.currency, t.transaction_type, c.name AS category,
                   t.is_recurring, t.is_anomaly, t.is_manual_override
            {base} ORDER BY t.transaction_date DESC, t.transaction_id DESC LIMIT ? OFFSET ?""",
        params + [limit, offset],
    ).fetchall()
    return {"total": total, "limit": limit, "offset": offset, "items": [dict(r) for r in rows]}


@router.patch("/transactions/{transaction_id}/category")
def change_category(
    transaction_id: int,
    body: CategoryChangeIn,
    user_id: str = Depends(current_user_id),
    conn: sqlite3.Connection = Depends(get_db),
):
    if not conn.execute("SELECT 1 FROM categories WHERE name=?", (body.category,)).fetchone():
        raise HTTPException(422, f"Unknown category '{body.category}'")
    ensure_correction_schema(conn)
    # apply_manual_correction verifies ownership, so other users' rows return False.
    if not apply_manual_correction(conn, transaction_id, user_id, body.category, body.note or ""):
        raise HTTPException(404, "Transaction not found")
    return {"transaction_id": transaction_id, "category": body.category}
