"""Train three resource-aware RBA login-attack candidates from prepared splits."""
from __future__ import annotations

import json
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from xgboost import XGBClassifier

from ml.common.calibration import calibrate_prefit
from ml.common.ensemble import hard_vote, optimize_threshold, soft_vote
from ml.training.prepare_rba_dataset import FEATURES
from ml.training.train_public_text_url import metrics

ROOT = Path(__file__).resolve().parents[2]


def main() -> list[dict]:
    base = ROOT / "ml/datasets/account_takeover/processed"
    splits = {name: pd.read_csv(base / f"{name}.csv") for name in ("train", "validation", "test")}
    X_train, y_train = splits["train"][FEATURES], splits["train"]["label"].astype(int)
    X_val, y_val = splits["validation"][FEATURES], splits["validation"]["label"].astype(int)
    X_test, y_test = splits["test"][FEATURES], splits["test"]["label"].astype(int)
    candidates = {
        "xgboost_login_events": XGBClassifier(n_estimators=120, max_depth=5, learning_rate=.08, subsample=.85, colsample_bytree=.9, eval_metric="logloss", n_jobs=4, random_state=42, tree_method="hist"),
        "random_forest_login_events": RandomForestClassifier(n_estimators=160, max_features="sqrt", min_samples_leaf=3, n_jobs=4, class_weight="balanced_subsample", random_state=42),
        "logistic_login_events": LogisticRegression(max_iter=300, class_weight="balanced", solver="lbfgs", random_state=42),
    }
    output = ROOT / "ml/models/trained/login_attack/candidates"
    output.mkdir(parents=True, exist_ok=True)
    rows, fitted, val_probs, test_probs = [], {}, {}, {}
    for name, candidate in candidates.items():
        start = time.perf_counter()
        candidate.fit(X_train, y_train)
        candidate = calibrate_prefit(candidate, X_val, y_val, method="sigmoid")
        seconds = time.perf_counter() - start
        validation_probability = candidate.predict_proba(X_val)[:, 1]
        selection = optimize_threshold(y_val, validation_probability)
        test_probability = candidate.predict_proba(X_test)[:, 1]
        artifact = output / f"{name}.joblib"
        joblib.dump(candidate, artifact)
        fitted[name], val_probs[name], test_probs[name] = candidate, validation_probability, test_probability
        rows.append({"module": "login_attack", "model_id": name, "training_rows": len(y_train), "train_seconds": seconds, "artifact_bytes": artifact.stat().st_size, "threshold": selection["threshold"], "validation_f1": selection["validation_f1"], **metrics(y_test, test_probability, selection["threshold"])})
    names = list(fitted)
    validation_matrix = np.vstack([val_probs[name] for name in names])
    test_matrix = np.vstack([test_probs[name] for name in names])
    selection = optimize_threshold(y_val, soft_vote(validation_matrix))
    ensemble_metrics = metrics(y_test, soft_vote(test_matrix), selection["threshold"])
    ensemble_metrics["validation_f1"] = selection["validation_f1"]
    ensemble_metrics["hard_vote_accuracy"] = float(np.mean(hard_vote(test_matrix) == y_test.to_numpy()))
    rows.append({"module": "login_attack", "model_id": "soft_vote_ensemble", "threshold": selection["threshold"], **ensemble_metrics})
    joblib.dump({"models": fitted, "thresholds": {row["model_id"]: row["threshold"] for row in rows[:-1]}, "ensemble_threshold": selection["threshold"], "features": FEATURES}, output / "ensemble.joblib")
    pd.DataFrame(rows).to_csv(output / "model_comparison.csv", index=False)
    (output / "evaluation_report.json").write_text(json.dumps({"module": "login_attack", "test_set_used_for_final_metrics_only": True, "models": rows}, indent=2) + "\n", encoding="utf-8")
    (output / "model_card.md").write_text("# Login attack model card\n\nModels use the synthetic RBA dataset. This data is artificial and must not be treated as production validation. User IDs are group-disjoint across splits; categories are deterministically hashed. Thresholds were selected on validation data and final metrics use held-out test rows.\n", encoding="utf-8")
    return rows


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
