"""Train a clearly scoped baseline from validated email splits."""

from __future__ import annotations

import json
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.linear_model import LogisticRegression
from sklearn.svm import LinearSVC
from xgboost import XGBClassifier

from ml.common.ensemble import hard_vote, optimize_threshold, soft_vote
from ml.preprocessing.phishing.email_features import EMAIL_FEATURES
from ml.inference.email_predictor import EmailFeatureModel
from ml.training.train_public_text_url import metrics

ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    base = ROOT / "ml/datasets/phishing/processed"
    splits = {name: pd.read_csv(base / f"ceas_{name}.csv") for name in ("train", "validation", "test")}
    y_train = splits["train"]["label"].astype(int)
    y_val = splits["validation"]["label"].astype(int)
    y_test = splits["test"]["label"].astype(int)
    # Bound vocabulary and training rows for reliable local CPU execution. The
    # held-out validation/test partitions remain intact and untouched.
    for split in splits.values():
        split["text"] = split["text"].fillna("").astype(str).str.slice(0, 12000)
    if len(splits["train"]) > 6000:
        source_train = splits["train"]
        splits["train"] = pd.concat(
            [part.sample(n=min(len(part), 1500), random_state=42)
             for _, part in source_train.groupby("label")],
            ignore_index=True,
        ).sample(frac=1, random_state=42).reset_index(drop=True)
        y_train = splits["train"]["label"].astype(int)
    word = TfidfVectorizer(analyzer="word", ngram_range=(1, 2), min_df=2, max_features=12000, sublinear_tf=True, dtype=np.float32)
    char = TfidfVectorizer(analyzer="char", ngram_range=(3, 5), min_df=3, max_features=12000, sublinear_tf=True, dtype=np.float32)
    text_model = Pipeline([("tfidf", FeatureUnion([("word", word), ("char", char)])), ("classifier", LogisticRegression(max_iter=250, class_weight="balanced", solver="liblinear", random_state=42))])
    svc = CalibratedClassifierCV(LinearSVC(class_weight="balanced", random_state=42), method="sigmoid", cv=2)
    char_model = Pipeline([("tfidf", TfidfVectorizer(analyzer="char", ngram_range=(3, 5), min_df=3, max_features=12000, sublinear_tf=True, dtype=np.float32)), ("classifier", svc)])
    models = {"tfidf_word_char_logistic": text_model, "engineered_xgboost": EmailFeatureModel(XGBClassifier(n_estimators=50, max_depth=4, learning_rate=.08, eval_metric="logloss", n_jobs=4, random_state=42, tree_method="hist")), "char_tfidf_calibrated_svm": char_model}
    rows, test_predictions, validation_predictions = [], {}, {}
    output = ROOT / "ml/models/trained/phishing/candidates"
    output.mkdir(parents=True, exist_ok=True)
    for name, model in models.items():
        start = time.perf_counter()
        model.fit(splits["train"]["text"], y_train)
        seconds = time.perf_counter() - start
        print(f"phishing_email: trained {name} in {seconds:.1f}s", flush=True)
        val_prob = model.predict_proba(splits["validation"]["text"])[:, 1]
        selection = optimize_threshold(y_val, val_prob)
        test_prob = model.predict_proba(splits["test"]["text"])[:, 1]
        model_path = output / f"{name}.joblib"
        joblib.dump(model, model_path)
        validation_predictions[name] = val_prob
        test_predictions[name] = test_prob
        rows.append({"module": "phishing_email", "model_id": name, "training_rows": len(y_train), "train_seconds": seconds, "artifact_bytes": model_path.stat().st_size, "threshold": selection["threshold"], "validation_f1": selection["validation_f1"], **metrics(y_test, test_prob, selection["threshold"])})
    val_matrix, test_matrix = np.vstack(list(validation_predictions.values())), np.vstack(list(test_predictions.values()))
    ensemble_selection = optimize_threshold(y_val, soft_vote(val_matrix))
    ensemble_probability = soft_vote(test_matrix)
    ensemble_metrics = metrics(y_test, ensemble_probability, ensemble_selection["threshold"])
    ensemble_metrics["validation_f1"] = ensemble_selection["validation_f1"]
    ensemble_metrics["hard_vote_accuracy"] = float(np.mean(hard_vote(test_matrix) == y_test.to_numpy()))
    rows.append({"module": "phishing_email", "model_id": "soft_vote_ensemble", "threshold": ensemble_selection["threshold"], "train_seconds": None, "artifact_bytes": None, **ensemble_metrics})
    joblib.dump({"models": models, "thresholds": {row["model_id"]: row["threshold"] for row in rows[:-1]}, "ensemble_threshold": ensemble_selection["threshold"]}, output / "ensemble.joblib")
    pd.DataFrame(rows).to_csv(output / "model_comparison.csv", index=False)
    (output / "evaluation_report.json").write_text(json.dumps({"module": "phishing_email", "test_set_used_for_final_metrics_only": True, "models": rows}, indent=2) + "\n", encoding="utf-8")
    (output / "model_card.md").write_text("# Phishing email baseline model card\n\nTrained and evaluated on the CEAS_08 email corpus using sender-domain grouped splits. This historical dataset is not representative of current threats; the evaluation does not establish production performance. Thresholds were selected on validation only; the test set was held out for final metrics.\n", encoding="utf-8")
    (output / "dataset_report.md").write_text("# CEAS_08 dataset report\n\nThe official Zenodo CSV contains 39,154 rows with binary labels. Exact text duplicates were removed before splitting; sender-domain groups are disjoint across train, validation and test. Training used a deterministic, label-stratified 3,000-row subset of the training partition to fit within local resources. Validation and test partitions were not sampled. See `ml/datasets/phishing/processed/ceas_split_report.json` for counts, checksum and group-overlap evidence.\n", encoding="utf-8")
    (output / "training_report.md").write_text("# Phishing email training report\n\nThree candidates were trained on the CEAS_08 sender-grouped training partition: word/character TF-IDF logistic regression, engineered email features with XGBoost, and calibrated character TF-IDF linear SVM. A deterministic 3,000-row balanced subset was used for fitting. Thresholds were selected from the grouped validation split; final metrics use the untouched grouped test split. The 2008 dataset and reduced training subset limit generalization.\n", encoding="utf-8")
    (output / "explainability_report.md").write_text("# Phishing email explainability report\n\nInference returns the largest signed per-token contributions from the fitted TF-IDF logistic regression, alongside per-candidate probabilities. Contributions describe model behavior and are not causal explanations.\n", encoding="utf-8")
    best = max(rows[:-1], key=lambda row: row["f1"])
    cm = best["confusion_matrix"]
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(4, 3.5))
        matrix = np.array([[cm["tn"], cm["fp"]], [cm["fn"], cm["tp"]]])
        ax.imshow(matrix, cmap="Blues")
        ax.set(xticks=[0, 1], yticks=[0, 1], xticklabels=["benign", "phishing"], yticklabels=["benign", "phishing"], xlabel="Predicted", ylabel="Actual", title=f"CEAS_08: {best['model_id']}")
        for i in range(2):
            for j in range(2): ax.text(j, i, str(matrix[i, j]), ha="center", va="center")
        fig.tight_layout(); fig.savefig(output / "confusion_matrix.png", dpi=150); plt.close(fig)
    except ImportError:
        pass
    reports = ROOT / "ml/reports/phishing_email"
    reports.mkdir(parents=True, exist_ok=True)
    for filename in ("evaluation_report.json", "model_comparison.csv", "model_card.md", "dataset_report.md", "training_report.md", "explainability_report.md", "confusion_matrix.png"):
        (reports / filename).write_bytes((output / filename).read_bytes())
    print(json.dumps(rows, indent=2))


if __name__ == "__main__": main()
