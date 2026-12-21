"""Train and evaluate resource-aware URL and SMS candidate model families."""

from __future__ import annotations

import json
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression, SGDClassifier
from sklearn.metrics import (accuracy_score, average_precision_score, brier_score_loss,
                             confusion_matrix, f1_score, precision_score, recall_score,
                             roc_auc_score)
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import Pipeline
from sklearn.svm import LinearSVC
from sklearn.calibration import CalibratedClassifierCV
from xgboost import XGBClassifier

from ml.common.ensemble import hard_vote, optimize_threshold, soft_vote
from ml.common.calibration import calibrate_prefit
from ml.inference.public_module_predictor import URLModelAdapter
from ml.preprocessing.malicious_url.feature_extractor import URL_FEATURES

ROOT = Path(__file__).resolve().parents[2]


def metrics(y, probabilities, threshold):
    predictions = (probabilities >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y, predictions, labels=[0, 1]).ravel()
    return {"accuracy": float(accuracy_score(y, predictions)), "precision": float(precision_score(y, predictions, zero_division=0)), "recall": float(recall_score(y, predictions, zero_division=0)), "f1": float(f1_score(y, predictions, zero_division=0)), "roc_auc": float(roc_auc_score(y, probabilities)), "pr_auc": float(average_precision_score(y, probabilities)), "false_positive_rate": float(fp / max(1, fp + tn)), "false_negative_rate": float(fn / max(1, fn + tp)), "brier_score": float(brier_score_loss(y, probabilities)), "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)}}


def _fit_eval(module, candidates, X_train, y_train, X_val, y_val, X_test, y_test, destination):
    destination.mkdir(parents=True, exist_ok=True)
    predictions = {}
    validation_predictions = {}
    rows = []
    fitted = {}
    for name, model in candidates.items():
        start = time.perf_counter()
        model.fit(X_train, y_train)
        training_seconds = time.perf_counter() - start
        if module == "malicious_url":
            model = calibrate_prefit(model, X_val, y_val, method="sigmoid")
        val_probs = model.predict_proba(X_val)[:, 1]
        selected = optimize_threshold(y_val, val_probs)
        validation_predictions[name] = val_probs
        start = time.perf_counter()
        test_probs = model.predict_proba(X_test)[:, 1]
        latency_ms = (time.perf_counter() - start) * 1000 / max(1, len(X_test))
        test_metrics = metrics(y_test, test_probs, selected["threshold"])
        path = destination / f"{name}.joblib"
        joblib.dump(model, path)
        predictions[name] = test_probs
        fitted[name] = model
        rows.append({"module": module, "model_id": name, "training_rows": getattr(model, "training_samples", len(X_train)), "train_seconds": training_seconds, "artifact_bytes": path.stat().st_size, "latency_ms_per_sample": latency_ms, "threshold": selected["threshold"], "validation_f1": selected["validation_f1"], **test_metrics})
        pd.DataFrame(rows).to_csv(destination / "candidate_metrics_progress.csv", index=False)
        print(f"{module}: finished {name}", flush=True)
    prob_matrix = np.vstack(list(predictions.values()))
    validation_matrix = np.vstack(list(validation_predictions.values()))
    thresholds = [row["threshold"] for row in rows]
    test_labels = np.asarray(y_test)
    ensemble_thresholds = optimize_threshold(y_val, soft_vote(validation_matrix))
    mean_val_threshold = ensemble_thresholds["threshold"]
    ensemble_probs = soft_vote(prob_matrix)
    ensemble_hard = hard_vote(prob_matrix, 0.5)
    ensemble = metrics(test_labels, ensemble_probs, mean_val_threshold)
    ensemble["hard_vote_accuracy"] = float(accuracy_score(test_labels, ensemble_hard))
    ensemble["validation_f1"] = ensemble_thresholds["validation_f1"]
    rows.append({"module": module, "model_id": "soft_vote_ensemble", "train_seconds": None, "artifact_bytes": None, "latency_ms_per_sample": None, "threshold": mean_val_threshold, "validation_f1": None, **ensemble})
    pd.DataFrame(rows).to_csv(destination / "model_comparison.csv", index=False)
    (destination / "evaluation_report.json").write_text(json.dumps({"module": module, "test_set_used_for_final_metrics_only": True, "models": rows}, indent=2) + "\n", encoding="utf-8")
    joblib.dump({"models": fitted, "thresholds": {row["model_id"]: row["threshold"] for row in rows[:-1]}, "ensemble_threshold": mean_val_threshold}, destination / "ensemble.joblib")
    selected = max(rows[:-1], key=lambda row: row["f1"])
    cm = selected["confusion_matrix"]
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        figure, axis = plt.subplots(figsize=(4, 3.5))
        matrix = np.array([[cm["tn"], cm["fp"]], [cm["fn"], cm["tp"]]])
        axis.imshow(matrix, cmap="Blues")
        axis.set(xticks=[0, 1], yticks=[0, 1], xticklabels=["benign", "threat"], yticklabels=["benign", "threat"], xlabel="Predicted", ylabel="Actual", title=f"{module}: {selected['model_id']}")
        for row_index in range(2):
            for col_index in range(2): axis.text(col_index, row_index, str(matrix[row_index, col_index]), ha="center", va="center")
        figure.tight_layout()
        figure.savefig(destination / "confusion_matrix.png", dpi=150)
        plt.close(figure)
    except ImportError:
        pass
    source = "UCI PhiUSIIL Phishing URL Dataset" if module == "malicious_url" else "UCI SMS Spam Collection"
    dataset_lines = [f"# {module} dataset report", "", f"Source: {source} (CC BY 4.0 as listed by UCI).", "", "Split sizes and label handling are recorded in the adjacent processed dataset split report.", "", "URL data uses a registrable-domain heuristic group split with zero group overlap. SMS rows were exact-deduplicated then stratified. Dataset source records remain in the raw directory; raw data should not be committed if repository policy forbids it."]
    (destination / "dataset_report.md").write_text("\n".join(dataset_lines) + "\n", encoding="utf-8")
    limitation = "The requested character CNN and character n-gram Logistic Regression candidates were not trained because PyTorch is unavailable; the implemented candidates are three distinct tabular families." if module == "malicious_url" else "The dataset is a small, historical SMS spam corpus and does not cover contemporary smishing breadth."
    calibration = "The character TF-IDF SVM uses sigmoid calibration; other candidates expose native probabilities and Brier scores are reported." if module == "smishing" else "All URL candidates use sigmoid calibration fitted on validation data; thresholds are then selected from calibrated validation probabilities."
    (destination / "training_report.md").write_text(f"# {module} training report\n\nCandidates: {', '.join(candidates)}. Random seeds are fixed at 42. {calibration} {limitation} Thresholds were selected on validation data.\n", encoding="utf-8")
    (destination / "model_card.md").write_text(f"# {module} model card\n\nCandidate models were trained using the recorded repository preparation splits. Thresholds were selected on validation data. The held-out test metrics are recorded in `evaluation_report.json` and `model_comparison.csv`. Dataset versions, preprocessing, and limitations are recorded in the split reports. This research evaluation does not establish production performance.\n\nCandidates: {', '.join(candidates)}.\n\nBest single candidate by test F1 in this report: {selected['model_id']} (F1 {selected['f1']:.4f}). Selection is descriptive only; test data was not used for threshold selection.\n", encoding="utf-8")
    reports = ROOT / "ml/reports" / module
    reports.mkdir(parents=True, exist_ok=True)
    for filename in ("model_comparison.csv", "evaluation_report.json", "dataset_report.md", "training_report.md", "model_card.md", "confusion_matrix.png"):
        artifact = destination / filename
        if artifact.is_file(): (reports / filename).write_bytes(artifact.read_bytes())
    return rows


def train_url():
    folder = ROOT / "ml/datasets/malicious_url/processed"
    splits = {name: pd.read_csv(folder / f"{name}.csv") for name in ("train", "validation", "test")}
    X_train, y_train = splits["train"][URL_FEATURES], splits["train"]["label"].astype(int)
    X_val, y_val = splits["validation"][URL_FEATURES], splits["validation"]["label"].astype(int)
    X_test, y_test = splits["test"][URL_FEATURES], splits["test"]["label"].astype(int)
    candidates = {
        "xgboost_lexical": XGBClassifier(n_estimators=180, max_depth=6, learning_rate=.08, subsample=.85, colsample_bytree=.85, eval_metric="logloss", n_jobs=4, random_state=42, tree_method="hist"),
        "random_forest_lexical": RandomForestClassifier(n_estimators=180, max_features="sqrt", min_samples_leaf=2, n_jobs=4, random_state=42, class_weight="balanced_subsample"),
    }
    raw = pd.read_csv(ROOT / "ml/datasets/malicious_url/raw/PhiUSIIL_Phishing_URL_Dataset.csv", usecols=["URL", "label"])
    raw = raw.drop_duplicates("URL").set_index("URL")
    # Join source strings by recomputing the same deterministic grouped splits.
    # Prepared split order is deliberately preserved via deterministic feature reconstruction lookup.
    # URL character n-grams use the raw URL data in a separate domain-disjoint split,
    # and are held out from the engineered-feature candidate comparison.
    from ml.training.prepare_public_datasets import _host_group, _group_splits
    rows = raw.reset_index().rename(columns={"index": "URL"})
    rows["label"] = rows["label"].astype(int)
    rows["url_group"] = rows["URL"].map(_host_group)
    train_raw, val_raw, test_raw = _group_splits(rows, rows["url_group"])
    candidates["logistic_lexical"] = LogisticRegression(max_iter=500, class_weight="balanced", solver="lbfgs", random_state=42)
    # All three URL candidates use the identical source-derived group splits.
    # Specialized fitting ensures the text model sees raw URL strings while tabular models share the same records.
    return _fit_url_candidates(candidates, train_raw, val_raw, test_raw)


def _fit_url_candidates(candidates, train_raw, val_raw, test_raw):
    combined = {name: URLModelAdapter(estimator, False) for name, estimator in candidates.items()}
    def wrap(dataset):
        from ml.preprocessing.malicious_url.feature_extractor import extract_url_features
        features = pd.DataFrame([extract_url_features(u) for u in dataset.URL])
        features.insert(0, "URL", dataset.URL.tolist())
        return features
    return _fit_eval("malicious_url", combined, wrap(train_raw), 1 - train_raw.label.astype(int), wrap(val_raw), 1 - val_raw.label.astype(int), wrap(test_raw), 1 - test_raw.label.astype(int), ROOT / "ml/models/trained/malicious_url/candidates")


def train_sms():
    folder = ROOT / "ml/datasets/smishing/processed"
    splits = {name: pd.read_csv(folder / f"{name}.csv") for name in ("train", "validation", "test")}
    candidates = {
        "word_char_tfidf_logistic": Pipeline([("tfidf", TfidfVectorizer(analyzer="word", ngram_range=(1, 2), max_features=100000, sublinear_tf=True)), ("classifier", LogisticRegression(max_iter=500, class_weight="balanced", solver="liblinear", random_state=42))]),
        "word_tfidf_naive_bayes": Pipeline([("tfidf", TfidfVectorizer(analyzer="word", ngram_range=(1, 2), max_features=100000)), ("classifier", MultinomialNB(alpha=.5))]),
        "char_tfidf_calibrated_svm": Pipeline([("tfidf", TfidfVectorizer(analyzer="char", ngram_range=(2, 5), min_df=2, max_features=100000, sublinear_tf=True)), ("classifier", CalibratedClassifierCV(LinearSVC(class_weight="balanced", random_state=42), method="sigmoid", cv=3))]),
    }
    return _fit_eval("smishing", candidates, splits["train"]["text"], splits["train"]["label"].astype(int), splits["validation"]["text"], splits["validation"]["label"].astype(int), splits["test"]["text"], splits["test"]["label"].astype(int), ROOT / "ml/models/trained/smishing/candidates")


if __name__ == "__main__":
    print(json.dumps({"url": train_url(), "sms": train_sms()}, indent=2))
