"""Inference adapter for calibrated RBA login-event candidates."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import joblib
import pandas as pd

from ml.training.prepare_rba_dataset import FEATURES, stable_code

ROOT = Path(__file__).resolve().parents[2]


def event_features(event: dict) -> pd.DataFrame:
    if not isinstance(event, dict):
        raise ValueError("login event must be an object")
    timestamp = event.get("timestamp")
    if isinstance(timestamp, str):
        timestamp = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    if not isinstance(timestamp, datetime):
        raise ValueError("event timestamp is required")
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)
    try:
        asn = float(event.get("asn", -1))
        rtt = float(event.get("rtt_ms", -1))
    except (TypeError, ValueError) as exc:
        raise ValueError("asn and rtt_ms must be numeric") from exc
    success_value = event.get("login_successful", False)
    if isinstance(success_value, str):
        if success_value.strip().lower() not in {"true", "false"}:
            raise ValueError("login_successful string must be true or false")
        success_value = success_value.strip().lower() == "true"
    elif not isinstance(success_value, bool):
        raise ValueError("login_successful must be a boolean")
    values = {"hour": timestamp.hour, "weekday": timestamp.weekday(), "login_success": int(success_value), "country_code": stable_code(event.get("country", ""), 2048), "asn": max(-1, min(asn, 10_000_000)), "rtt_ms": max(-1, min(rtt, 600_000)), "device_code": stable_code(event.get("device", "")), "browser_code": stable_code(event.get("browser", "")), "os_code": stable_code(event.get("os", ""))}
    return pd.DataFrame([{key: values[key] for key in FEATURES}], columns=FEATURES)


class LoginAttackPredictor:
    def __init__(self, artifact_path: str | Path | None = None):
        path = Path(artifact_path) if artifact_path else ROOT / "ml/models/trained/login_attack/candidates/ensemble.joblib"
        if not path.is_file():
            raise FileNotFoundError(f"login attack artifacts unavailable: {path}")
        self.artifacts = joblib.load(path)

    def predict(self, event: dict) -> dict:
        frame = event_features(event)
        outputs = {name: float(model.predict_proba(frame)[0, 1]) for name, model in self.artifacts["models"].items()}
        probability = sum(outputs.values()) / len(outputs)
        threshold = float(self.artifacts["ensemble_threshold"])
        return {"label": "attack" if probability >= threshold else "benign", "probability": probability, "threshold": threshold, "models": outputs, "model_thresholds": self.artifacts["thresholds"], "features": frame.iloc[0].to_dict(), "explanation": {"type": "event_feature_values", "evidence": frame.iloc[0].to_dict(), "caveat": "RBA is fully synthetic and the feature summary is not causal"}}
