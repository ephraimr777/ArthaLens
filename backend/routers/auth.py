import sqlite3
import uuid

from fastapi import APIRouter, Depends, HTTPException, status

from backend.deps import current_user_id, get_db
from backend.schemas import LoginIn, MeOut, RegisterIn, TokenOut
from backend.security import create_access_token, hash_password, verify_password
from src.utils.database import get_or_create_user

router = APIRouter(prefix="/api", tags=["auth"])

# Dummy hash so login takes similar time whether or not the email exists.
_DUMMY_HASH = hash_password("not-a-real-password")


@router.post("/auth/register", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
def register(body: RegisterIn, conn: sqlite3.Connection = Depends(get_db)):
    email = body.email.strip().lower()
    if len(body.password.encode()) > 72:
        raise HTTPException(422, "Password must be at most 72 UTF-8 bytes")
    if conn.execute("SELECT 1 FROM accounts WHERE email=?", (email,)).fetchone():
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")
    user_id = f"acct_{uuid.uuid4().hex[:12]}"
    get_or_create_user(conn, user_id, body.display_name or email.split("@")[0], is_synthetic=0)
    try:
        with conn:
            conn.execute(
                "INSERT INTO accounts(email, password_hash, user_id) VALUES (?,?,?)",
                (email, hash_password(body.password), user_id),
            )
    except sqlite3.IntegrityError:
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")
    return TokenOut(access_token=create_access_token(user_id))


@router.post("/auth/login", response_model=TokenOut)
def login(body: LoginIn, conn: sqlite3.Connection = Depends(get_db)):
    row = conn.execute(
        "SELECT user_id, password_hash FROM accounts WHERE email=?",
        (body.email.strip().lower(),),
    ).fetchone()
    ok = verify_password(body.password, row["password_hash"] if row else _DUMMY_HASH)
    if not row or not ok:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    return TokenOut(access_token=create_access_token(row["user_id"]))


@router.get("/me", response_model=MeOut)
def me(user_id: str = Depends(current_user_id), conn: sqlite3.Connection = Depends(get_db)):
    row = conn.execute(
        """SELECT a.email, u.display_name FROM accounts a
           JOIN users u ON u.user_id = a.user_id WHERE a.user_id=?""",
        (user_id,),
    ).fetchone()
    if not row:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account no longer exists")
    return MeOut(user_id=user_id, email=row["email"], display_name=row["display_name"])
