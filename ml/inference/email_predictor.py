"""Load the phishing-email baseline artifacts when available."""

from __future__ import annotations

from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from ml.preprocessing.phishing.email_features import EMAIL_FEATURES, extract_email_features

ROOT = Path(__file__).resolve().parents[2]


class EmailFeatureModel:
    """Pickle-stable adapter for the engineered email feature model."""
    def __init__(self, estimator): self.estimator = estimator
    def fit(self, X, y):
        values = pd.DataFrame([extract_email_features(text) for text in X], columns=EMAIL_FEATURES)
        self.estimator.fit(values, y)
        self.classes_ = np.asarray([0, 1])
        return self
    def predict_proba(self, X):
        values = pd.DataFrame([extract_email_features(text) for text in X], columns=EMAIL_FEATURES)
        return self.estimator.predict_proba(values)


class PhishingEmailPredictor:
    def __init__(self, artifact_path: str | Path | None = None):
        self.path = Path(artifact_path) if artifact_path else ROOT / "ml/models/trained/phishing/candidates/ensemble.joblib"
        if not self.path.is_file(): raise FileNotFoundError(f"phishing email artifacts unavailable: {self.path}")
        self.artifacts = joblib.load(self.path)

    def predict(self, text: str) -> dict:
        if not isinstance(text, str) or not text.strip(): raise ValueError("email text must be non-empty")
        outputs = {name: float(model.predict_proba([text])[0, 1]) for name, model in self.artifacts["models"].items()}
        probability = float(np.mean(list(outputs.values())))
        threshold = float(self.artifacts["ensemble_threshold"])
        evidence = []
        logistic = self.artifacts["models"].get("tfidf_word_char_logistic")
        if hasattr(logistic, "named_steps"):
            vectorizer = logistic.named_steps["tfidf"]
            classifier = logistic.named_steps["classifier"]
            vector = vectorizer.transform([text])
            contributions = vector.multiply(classifier.coef_[0]).tocoo()
            names = vectorizer.get_feature_names_out()
            evidence = [{"feature": str(names[index]), "contribution": float(value)} for index, value in sorted(zip(contributions.col, contributions.data), key=lambda pair: abs(pair[1]), reverse=True)[:8]]
        return {"label": "phishing" if probability >= threshold else "benign", "probability": probability, "threshold": threshold, "model_thresholds": self.artifacts["thresholds"], "models": outputs, "explanation": {"type": "tfidf_linear_contributions", "evidence": evidence, "caveat": "dataset source bias is substantial; evidence is not causal"}}
