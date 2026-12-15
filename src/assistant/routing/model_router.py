"""Trained routers (R1 TF-IDF + logistic regression, R2 fine-tuned transformer) behind the Router interface.

Heavy libraries (scikit-learn / torch / transformers) are imported lazily, so the assistant runs without
them when ``router.type`` is ``rule_based``. The model kind is detected from the saved path:
a ``*.joblib`` file is a scikit-learn pipeline, a directory is a Hugging Face sequence-classification model.
"""

from __future__ import annotations

from pathlib import Path

from assistant.routing.base import RouteLabel, RoutePrediction

LABELS: tuple[RouteLabel, ...] = ("sql", "policy", "both")


class ModelRouter:
    def __init__(self, model_path: str | Path, max_length: int = 64, min_confidence: float = 0.0) -> None:
        self.path = Path(model_path)
        self.min_confidence = min_confidence  # below this the safe route 'both' is used
        if not self.path.exists():
            raise FileNotFoundError(f"Router model not found: {self.path}")
        self.max_length = max_length
        if self.path.suffix == ".joblib":
            import joblib

            self._pipeline = joblib.load(self.path)
            self._kind = "sklearn"
        else:
            import torch
            from transformers import AutoModelForSequenceClassification, AutoTokenizer

            self._torch = torch
            self._tokenizer = AutoTokenizer.from_pretrained(self.path)
            self._model = AutoModelForSequenceClassification.from_pretrained(self.path).eval()
            self._kind = "transformer"

    def predict(self, question: str) -> RoutePrediction:
        if self._kind == "sklearn":
            probabilities = self._pipeline.predict_proba([question])[0]
            classes = list(self._pipeline.classes_)
        else:
            encoded = self._tokenizer(question, truncation=True, max_length=self.max_length, return_tensors="pt")
            with self._torch.no_grad():
                probabilities = self._torch.softmax(self._model(**encoded).logits[0], dim=-1).tolist()
            classes = [self._model.config.id2label[i] for i in range(len(probabilities))]
        best = max(range(len(probabilities)), key=probabilities.__getitem__)
        label = str(classes[best])
        if label not in LABELS:
            raise ValueError(f"Model predicted unknown route label {label!r}")
        confidence = float(probabilities[best])
        if confidence < self.min_confidence:
            return RoutePrediction("both", confidence, fallback=True)
        return RoutePrediction(label, confidence)
