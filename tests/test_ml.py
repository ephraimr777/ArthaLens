"""ML categorizer tests: normalisation, held-out behaviour, API suggestions & isolation."""
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.ml.lexicon import BRANDS
from src.ml.model import MLCategorizer, normalize
from src.ml.synth import make_dataset

SAMPLE = Path(__file__).resolve().parent.parent / "data" / "sample" / "synthetic_12_month_statement.csv"


def test_normalize_strips_refs_and_gateways():
    assert normalize("UPI/785821/APOLLO PHARMACY/okhdfcbank") == "apollo pharmacy"
    assert normalize("POS 8353 PVR CINEMAS BLR") == "pvr cinemas"
    assert normalize(None) == ""


def test_synthetic_data_is_deterministic_and_covers_all_categories():
    a = make_dataset(BRANDS, 3, seed=1)
    b = make_dataset(BRANDS, 3, seed=1)
    assert a == b and set(a[1]) == set(BRANDS)


def test_model_learns_keyword_semantics_on_unseen_brands():
    held_out = {"Apollo Pharmacy", "PVR Cinemas", "HP Petrol Pump"}
    X, y, _ = make_dataset(BRANDS, 20, seed=3, brands_allowed={b for v in BRANDS.values() for b in v} - held_out)
    m = MLCategorizer.train(X, y)
    probe = {"UPI/123456/CITY PHARMACY/ybl": "Healthcare", "PVR CINEMAS": "Entertainment",
             "POS 1234 PETROL PUMP": "Transportation"}
    got = [m.predict_proba([t], 1)[0][0][0] for t in probe]
    assert got == list(probe.values())


def test_model_save_load_roundtrip(tmp_path):
    X, y, _ = make_dataset(BRANDS, 5, seed=2)
    m = MLCategorizer.train(X, y, meta={"v": 1})
    m.save(tmp_path / "m.joblib")
    m2 = MLCategorizer.load(tmp_path / "m.joblib")
    assert m2.meta == {"v": 1}
    assert m2.predict_proba(["NETFLIX"], 1) == m.predict_proba(["NETFLIX"], 1)


def test_hybrid_not_worse_than_rules_on_heldout_brands():
    from scripts.evaluate_ml import main
    import contextlib, io
    with contextlib.redirect_stdout(io.StringIO()):
        res = main(per_brand=8, folds=3)
    assert res["hybrid_rules_then_ml"]["accuracy"] >= res["rules"]["accuracy"]


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ARTHALENS_DB_PATH", str(tmp_path / "ml_api.db"))
    from backend.main import app
    with TestClient(app) as c:
        yield c


def _auth(client, email):
    r = client.post("/api/auth/register", json={"email": email, "password": "correct-horse-1"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_ml_endpoints_require_auth(client):
    assert client.get("/api/ml/model").status_code == 401
    assert client.get("/api/ml/review-queue").status_code == 401


def test_suggestions_and_isolation(client):
    h1, h2 = _auth(client, "m1@example.com"), _auth(client, "m2@example.com")
    with open(SAMPLE, "rb") as f:
        client.post("/api/uploads", headers=h1, files={"file": (SAMPLE.name, f, "text/csv")})
    item = client.get("/api/transactions?txn_type=debit&limit=1", headers=h1).json()["items"][0]
    r = client.get(f"/api/ml/transactions/{item['transaction_id']}/suggestions", headers=h1)
    assert r.status_code == 200
    top = r.json()["ml_top3"]
    assert len(top) == 3 and abs(sum(p["probability"] for p in top)) <= 1.0
    assert top[0]["probability"] >= top[1]["probability"]
    assert client.get(f"/api/ml/transactions/{item['transaction_id']}/suggestions", headers=h2).status_code == 404
    info = client.get("/api/ml/model", headers=h1).json()
    assert "classes" in info["meta"]
    assert "synthetic" in info["evaluation_data_source"]
    assert "not production accuracy" in info["evaluation_data_source"]
    assert isinstance(client.get("/api/ml/review-queue", headers=h1).json(), list)
