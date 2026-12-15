"""R1: TF-IDF (word 1-2 grams + char 2-5 grams) + logistic regression; C chosen on validation macro-F1."""

from __future__ import annotations

import json

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from sklearn.pipeline import FeatureUnion, Pipeline

from common import LABELS, MODELS, load


def build(c: float) -> Pipeline:
    features = FeatureUnion([
        ("word", TfidfVectorizer(ngram_range=(1, 2), lowercase=True, sublinear_tf=True)),
        ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), lowercase=True, sublinear_tf=True)),
    ])
    return Pipeline([("tfidf", features), ("lr", LogisticRegression(C=c, max_iter=2000, class_weight="balanced"))])


def main() -> None:
    train, val = load("train"), load("val")
    x_train, y_train = [r["question"] for r in train], [r["label"] for r in train]
    x_val, y_val = [r["question"] for r in val], [r["label"] for r in val]
    best = (-1.0, None, None)
    for c in (0.1, 0.3, 1, 3, 10, 30, 100):
        model = build(c).fit(x_train, y_train)
        score = f1_score(y_val, model.predict(x_val), average="macro", labels=list(LABELS))
        print(f"C={c:<6} val macro-F1 {score:.4f}")
        if score > best[0]:
            best = (score, c, model)
    MODELS.mkdir(exist_ok=True)
    joblib.dump(best[2], MODELS / "tfidf_lr.joblib")
    (MODELS / "tfidf_lr.json").write_text(json.dumps({"C": best[1], "val_macro_f1": best[0]}, indent=2))
    print(f"best C={best[1]}  val macro-F1={best[0]:.4f}  saved models/tfidf_lr.joblib")


if __name__ == "__main__":
    main()
