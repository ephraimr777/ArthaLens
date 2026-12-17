"""
ML transaction categorizer: char+word TF-IDF -> logistic regression.

Narrations are normalised first (digits, gateway tokens and bank handles removed) so the
model learns from the merchant text rather than reference numbers.
"""
import re
import inspect
from pathlib import Path
from typing import Optional

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, Pipeline

MODEL_PATH = Path(__file__).resolve().parent.parent.parent / "models" / "categorizer.joblib"

_NOISE = re.compile(
    r"\b(upi|phonepe|paytm|gpay|bhim|pos|neft|imps|rtgs|order|ref|okhdfcbank|okicici|oksbi|ybl|axl|"
    r"pvt|ltd|india|technologies|store|blr|bangalore|mum|del|hyd|chn|pune|kol)\b"
)


def normalize(text: str) -> str:
    t = str(text or "").lower()
    t = re.sub(r"[\d]+", " ", t)
    t = re.sub(r"[^a-z\s.]", " ", t)
    t = _NOISE.sub(" ", t)
    return re.sub(r"\s+", " ", t).strip()


def build_pipeline() -> Pipeline:
    feats = FeatureUnion([
        ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True, min_df=1)),
        ("word", TfidfVectorizer(analyzer="word", ngram_range=(1, 2), sublinear_tf=True)),
    ])
    regularization = (
        {"alpha": 1 / 20}
        if "alpha" in inspect.signature(LogisticRegression).parameters
        else {"C": 20}
    )
    clf = LogisticRegression(**regularization, max_iter=2000, class_weight="balanced")
    return Pipeline([("features", feats), ("clf", clf)])


class MLCategorizer:
    def __init__(self, pipeline: Pipeline, meta: Optional[dict] = None):
        self.pipeline = pipeline
        self.meta = meta or {}

    @classmethod
    def train(cls, texts, labels, sample_weight=None, meta=None) -> "MLCategorizer":
        p = build_pipeline()
        X = [normalize(t) for t in texts]
        p.fit(X, labels, clf__sample_weight=sample_weight)
        return cls(p, meta)

    def predict_proba(self, texts, top_k: int = 3):
        """Return, per text, a list of (category, probability) sorted descending."""
        probs = self.pipeline.predict_proba([normalize(t) for t in texts])
        classes = self.pipeline.classes_
        out = []
        for row in probs:
            idx = row.argsort()[::-1][:top_k]
            out.append([(str(classes[i]), float(row[i])) for i in idx])
        return out

    def save(self, path: Path = MODEL_PATH) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump({"pipeline": self.pipeline, "meta": self.meta}, path)

    @classmethod
    def load(cls, path: Path = MODEL_PATH) -> "MLCategorizer":
        blob = joblib.load(path)
        return cls(blob["pipeline"], blob.get("meta"))
