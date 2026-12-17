"""FastAPI dependencies: per-request DB connection and the authenticated user."""
import sqlite3
from typing import Iterator

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.security import decode_access_token
from src.utils.database import get_connection, get_db_path, initialize_database

_bearer = HTTPBearer(auto_error=False)

ACCOUNTS_DDL = """
CREATE TABLE IF NOT EXISTS accounts (
    account_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    email          TEXT NOT NULL UNIQUE,
    password_hash  TEXT NOT NULL,
    user_id        TEXT NOT NULL UNIQUE REFERENCES users(user_id),
    created_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
"""


def init_backend_db() -> None:
    """Create core tables plus the auth table. Safe to call repeatedly."""
    conn = initialize_database(get_db_path(), seed_from_demo=False)
    with conn:
        conn.execute(ACCOUNTS_DDL)
    conn.close()


def get_db() -> Iterator[sqlite3.Connection]:
    conn = get_connection(get_db_path())
    try:
        yield conn
    finally:
        conn.close()


def current_user_id(
    creds: HTTPAuthorizationCredentials = Depends(_bearer),
) -> str:
    """Resolve the bearer token to a user_id; every data query is scoped to it."""
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated",
                            headers={"WWW-Authenticate": "Bearer"})
    try:
        return decode_access_token(creds.credentials)
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token",
                            headers={"WWW-Authenticate": "Bearer"})
