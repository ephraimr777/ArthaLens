"""API tests: auth, data isolation, upload pipeline, category correction."""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

SAMPLE = Path(__file__).resolve().parent.parent / "data" / "sample" / "synthetic_12_month_statement.csv"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ARTHALENS_DB_PATH", str(tmp_path / "api_test.db"))
    from backend.main import app
    with TestClient(app) as c:
        yield c


def _register(client, email="a@example.com", password="correct-horse-1"):
    r = client.post("/api/auth/register", json={"email": email, "password": password})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _upload(client, headers):
    with open(SAMPLE, "rb") as f:
        return client.post("/api/uploads", headers=headers, files={"file": (SAMPLE.name, f, "text/csv")})


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_protected_routes_require_token(client):
    for path in ["/api/me", "/api/overview", "/api/transactions", "/api/recurring", "/api/anomalies"]:
        assert client.get(path).status_code == 401
    assert client.get("/api/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_register_login_me(client):
    h = _register(client)
    me = client.get("/api/me", headers=h).json()
    assert me["email"] == "a@example.com" and me["user_id"].startswith("acct_")
    assert client.post("/api/auth/login", json={"email": "A@Example.com", "password": "correct-horse-1"}).status_code == 200
    assert client.post("/api/auth/login", json={"email": "a@example.com", "password": "wrong"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "x"}).status_code == 401


def test_duplicate_email_and_weak_password_rejected(client):
    _register(client)
    assert client.post("/api/auth/register", json={"email": "a@example.com", "password": "correct-horse-1"}).status_code == 409
    assert client.post("/api/auth/register", json={"email": "b@example.com", "password": "short"}).status_code == 422
    assert client.post("/api/auth/register", json={"email": "not-an-email", "password": "correct-horse-1"}).status_code == 422


def test_passwords_over_bcrypt_byte_limit_are_rejected(client):
    oversized = "é" * 37
    response = client.post(
        "/api/auth/register",
        json={"email": "unicode@example.com", "password": oversized},
    )
    assert response.status_code == 422
    assert client.post(
        "/api/auth/register",
        json={"email": "unicode@example.com", "password": "correct-horse-1"},
    ).status_code == 201
    assert client.post(
        "/api/auth/login",
        json={"email": "unicode@example.com", "password": "€" * 40},
    ).status_code == 401


def test_empty_account_has_zeroed_overview(client):
    h = _register(client)
    ov = client.get("/api/overview", headers=h).json()
    assert ov["transaction_count"] == 0 and ov["anomaly_count"] == 0


def test_upload_pipeline_and_analytics(client):
    h = _register(client)
    r = _upload(client, h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["inserted"] > 0 and body["invalid"] == 0

    ov = client.get("/api/overview", headers=h).json()
    assert ov["transaction_count"] == body["inserted"]
    assert ov["total_income"] > 0 and ov["total_expenses"] > 0
    assert client.get("/api/analytics/categories", headers=h).json()
    assert client.get("/api/analytics/monthly", headers=h).json()
    assert isinstance(client.get("/api/recurring", headers=h).json(), list)

    # re-upload of the same file is fully deduplicated
    again = _upload(client, h).json()
    assert again["inserted"] == 0 and again["duplicates"] == body["inserted"]


def test_users_cannot_see_each_others_data(client):
    h1 = _register(client, "one@example.com")
    h2 = _register(client, "two@example.com")
    _upload(client, h1)
    assert client.get("/api/overview", headers=h2).json()["transaction_count"] == 0
    assert client.get("/api/transactions", headers=h2).json()["total"] == 0
    txn_id = client.get("/api/transactions?limit=1", headers=h1).json()["items"][0]["transaction_id"]
    r = client.patch(f"/api/transactions/{txn_id}/category", headers=h2, json={"category": "Groceries"})
    assert r.status_code == 404


def test_transaction_filters_and_pagination(client):
    h = _register(client)
    _upload(client, h)
    page = client.get("/api/transactions?limit=5&offset=0", headers=h).json()
    assert len(page["items"]) == 5 and page["total"] > 5
    debits = client.get("/api/transactions?txn_type=debit&limit=500", headers=h).json()
    assert all(i["transaction_type"] == "debit" for i in debits["items"])
    assert client.get("/api/transactions?txn_type=bogus", headers=h).status_code == 422
    # SQL-injection style input is treated as a literal search string
    r = client.get("/api/transactions", headers=h, params={"q": "'; DROP TABLE transactions;--"})
    assert r.status_code == 200 and r.json()["total"] == 0
    assert client.get("/api/overview", headers=h).json()["transaction_count"] > 0


def test_manual_category_change(client):
    h = _register(client)
    _upload(client, h)
    item = client.get("/api/transactions?limit=1", headers=h).json()["items"][0]
    target = "Entertainment" if item["category"] != "Entertainment" else "Shopping"
    r = client.patch(f"/api/transactions/{item['transaction_id']}/category", headers=h, json={"category": target})
    assert r.status_code == 200
    after = client.get(f"/api/transactions?limit=1", headers=h).json()["items"][0]
    assert after["category"] == target and after["is_manual_override"] == 1
    assert client.patch(f"/api/transactions/{item['transaction_id']}/category", headers=h,
                        json={"category": "NoSuchCategory"}).status_code == 422


def test_upload_validation(client):
    h = _register(client)
    r = client.post("/api/uploads", headers=h, files={"file": ("evil.exe", b"x", "application/octet-stream")})
    assert r.status_code == 415
    r = client.post("/api/uploads", headers=h, files={"file": ("empty.csv", b"", "text/csv")})
    assert r.status_code == 400
    r = client.post("/api/uploads", headers=h, files={"file": ("junk.csv", b"foo,bar\n1,2\n", "text/csv")})
    assert r.status_code == 422
