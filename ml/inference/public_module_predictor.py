"""Load saved URL and SMS candidates for inference without training data."""

from __future__ import annotations

from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, ClassifierMixin

from ml.preprocessing.malicious_url.feature_extractor import URL_FEATURES, extract_url_features

ROOT = Path(__file__).resolve().parents[2]


class URLModelAdapter(ClassifierMixin, BaseEstimator):
    """Pickle-stable interface for lexical and text URL candidates."""
    def __init__(self, estimator, text: bool):
        self.estimator = estimator
        self.text = text
        self.training_samples = None
    def fit(self, X, y):
        values = X["URL"].tolist() if self.text else X[URL_FEATURES]
        self.estimator.fit(values, y)
        self.training_samples = len(y)
        self.classes_ = np.asarray([0, 1])
        return self
    def predict_proba(self, X):
        values = X["URL"].tolist() if self.text else X[URL_FEATURES]
        return self.estimator.predict_proba(values)


class PublicModulePredictor:
    def __init__(self, module_id: str):
        if module_id not in {"malicious_url", "smishing"}:
            raise ValueError("unsupported public module")
        self.module_id = module_id
        path = ROOT / "ml/models/trained" / module_id / "candidates/ensemble.joblib"
        if not path.is_file(): raise FileNotFoundError(f"trained ensemble is unavailable: {path}")
        self.artifacts = joblib.load(path)

    def predict_url(self, url: str) -> dict:
        if self.module_id != "malicious_url": raise ValueError("predict_url requires malicious_url module")
        features = extract_url_features(url)
        frame = pd.DataFrame([{**features, "URL": url}], columns=["URL"] + URL_FEATURES)
        outputs = {}
        for name, model in self.artifacts["models"].items():
            outputs[name] = float(model.predict_proba(frame)[0, 1])
        ensemble_probability = float(np.mean(list(outputs.values())))
        threshold = float(self.artifacts["ensemble_threshold"])
        xgb = self.artifacts["models"].get("xgboost_lexical")
        ranked = []
        estimator = getattr(xgb, "estimator", None)
        for _ in range(3):
            if estimator is None or not hasattr(estimator, "estimator"): break
            estimator = estimator.estimator
        if xgb is not None and hasattr(estimator, "feature_importances_"):
            ranked = [{"feature": name, "observed_value": float(features[name]), "global_importance": float(importance)} for name, importance in sorted(zip(URL_FEATURES, estimator.feature_importances_), key=lambda pair: pair[1], reverse=True)[:5]]
        return {"module_id": self.module_id, "probability": ensemble_probability, "label": "malicious" if ensemble_probability >= threshold else "benign", "threshold": threshold, "models": outputs, "model_thresholds": self.artifacts["thresholds"], "features": features, "explanation": {"type": "global_feature_importance_with_observed_values", "evidence": ranked, "caveat": "feature importance is not causal evidence"}}

    def predict_text(self, text: str) -> dict:
        if self.module_id != "smishing": raise ValueError("predict_text requires smishing module")
        if not isinstance(text, str) or not text.strip(): raise ValueError("text must be non-empty")
        outputs = {}
        evidence = []
        for name, model in self.artifacts["models"].items():
            outputs[name] = float(model.predict_proba([text])[0, 1])
            if not evidence and hasattr(model, "named_steps"):
                vectorizer = model.named_steps.get("tfidf")
                classifier = model.named_steps.get("classifier")
                if vectorizer is not None and classifier is not None:
                    vector = vectorizer.transform([text])
                    weights = getattr(classifier, "coef_", None)
                    if weights is not None:
                        contributions = vector.multiply(weights[0]).tocoo()
                        names = vectorizer.get_feature_names_out()
                        ranked = sorted(((str(names[index]), float(value)) for index, value in zip(contributions.col, contributions.data)), key=lambda item: abs(item[1]), reverse=True)[:8]
                        evidence = [{"feature": token, "contribution": value} for token, value in ranked]
        ensemble_probability = float(np.mean(list(outputs.values())))
        threshold = float(self.artifacts["ensemble_threshold"])
        return {"module_id": self.module_id, "probability": ensemble_probability, "label": "smishing" if ensemble_probability >= threshold else "benign", "threshold": threshold, "models": outputs, "model_thresholds": self.artifacts["thresholds"], "explanation": {"type": "tfidf_linear_contributions", "evidence": evidence, "caveat": "token contributions describe this model output and are not causal evidence"}}
