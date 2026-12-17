import sqlite3

from fastapi import APIRouter, Depends, Query

from backend.deps import current_user_id, get_db
from backend.utils import clean, df_to_records
from src.analytics import financial as fin
from src.detection.anomaly import get_anomalies_from_db
from src.detection.recurring import get_recurring_from_db

router = APIRouter(prefix="/api", tags=["analytics"])


@router.get("/overview")
def overview(user_id: str = Depends(current_user_id), conn: sqlite3.Connection = Depends(get_db)):
    data = fin.financial_overview(conn, user_id)
    data["anomaly_count"] = conn.execute(
        "SELECT COUNT(*) FROM anomaly_results WHERE user_id=?", (user_id,)
    ).fetchone()[0]
    return clean(data)


@router.get("/analytics/categories")
def categories(user_id: str = Depends(current_user_id), conn: sqlite3.Connection = Depends(get_db)):
    return df_to_records(fin.category_spending(conn, user_id))


@router.get("/analytics/merchants")
def merchants(
    n: int = Query(10, ge=1, le=50),
    user_id: str = Depends(current_user_id),
    conn: sqlite3.Connection = Depends(get_db),
):
    return df_to_records(fin.top_merchants(conn, user_id, n))


@router.get("/analytics/monthly")
def monthly(user_id: str = Depends(current_user_id), conn: sqlite3.Connection = Depends(get_db)):
    return df_to_records(fin.monthly_summary(conn, user_id))


@router.get("/analytics/payment-methods")
def payment_methods(user_id: str = Depends(current_user_id), conn: sqlite3.Connection = Depends(get_db)):
    return df_to_records(fin.payment_method_distribution(conn, user_id))


@router.get("/analytics/cashflow")
def cashflow(user_id: str = Depends(current_user_id), conn: sqlite3.Connection = Depends(get_db)):
    return clean(fin.cash_flow_summary(conn, user_id))


@router.get("/recurring")
def recurring(user_id: str = Depends(current_user_id), conn: sqlite3.Connection = Depends(get_db)):
    return clean(get_recurring_from_db(conn, user_id))


@router.get("/anomalies")
def anomalies(user_id: str = Depends(current_user_id), conn: sqlite3.Connection = Depends(get_db)):
    return clean(get_anomalies_from_db(conn, user_id))
