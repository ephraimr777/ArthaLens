import sqlite3

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from backend.config import get_settings
from backend.deps import current_user_id, get_db
from src.categorization.categorizer import apply_categories_to_db
from src.detection.anomaly import detect_anomalies
from src.detection.recurring import detect_recurring
from src.ingestion.pipeline import ingest_file

router = APIRouter(prefix="/api", tags=["uploads"])
_ALLOWED = {"csv": "csv", "xlsx": "xlsx"}


@router.post("/uploads")
async def upload_statement(
    file: UploadFile = File(...),
    user_id: str = Depends(current_user_id),
    conn: sqlite3.Connection = Depends(get_db),
):
    name = file.filename or "upload"
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in _ALLOWED:
        raise HTTPException(415, "Only .csv and .xlsx statements are supported")
    limit = get_settings().max_upload_bytes
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, "File exceeds the 50 MB limit")
    if not data:
        raise HTTPException(400, "Empty file")

    result = ingest_file(
        source=data, user_id=user_id, file_name=name, db_conn=conn,
        source_type=_ALLOWED[ext], is_synthetic=0,
    )
    if not result.success:
        raise HTTPException(422, "; ".join(result.errors) or "Could not import this file")

    apply_categories_to_db(conn, user_id)
    detect_recurring(conn, user_id)
    detect_anomalies(conn, user_id)
    return {
        "file_name": name,
        "total_rows": result.total_rows,
        "inserted": result.inserted_rows,
        "duplicates": result.duplicate_rows,
        "invalid": result.invalid_rows,
    }
