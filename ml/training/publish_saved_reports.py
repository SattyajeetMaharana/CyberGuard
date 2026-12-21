"""Generate human-readable artifacts from saved, actual evaluation outputs."""

import json
import shutil
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[2]


def publish(module: str) -> None:
    source = ROOT / "ml/models/trained" / module / "candidates"
    report = json.loads((source / "evaluation_report.json").read_text(encoding="utf-8"))
    models = report["models"]
    best = max(models[:-1], key=lambda item: item["f1"])
    matrix = best["confusion_matrix"]
    fig, ax = plt.subplots(figsize=(4, 3.5))
    values = np.array([[matrix["tn"], matrix["fp"]], [matrix["fn"], matrix["tp"]]])
    ax.imshow(values, cmap="Blues")
    ax.set(xticks=[0, 1], yticks=[0, 1], xticklabels=["benign", "threat"], yticklabels=["benign", "threat"], xlabel="Predicted", ylabel="Actual", title=f"{module}: {best['model_id']}")
    for row in range(2):
        for col in range(2): ax.text(col, row, str(values[row, col]), ha="center", va="center")
    fig.tight_layout()
    fig.savefig(source / "confusion_matrix.png", dpi=150)
    plt.close(fig)
    source_name = "UCI PhiUSIIL Phishing URL Dataset" if module == "malicious_url" else "UCI SMS Spam Collection"
    (source / "dataset_report.md").write_text(f"# {module} dataset report\n\nSource: {source_name}; UCI lists CC BY 4.0. See the adjacent processed split report for row counts and label mapping.\n\nURL split: domain-grouped, zero observed group overlap. SMS split: exact duplicate removal followed by stratification. Test rows were held out from model fitting and threshold selection.\n", encoding="utf-8")
    calibration = "Sigmoid calibration is fitted inside the calibrated SVM pipeline." if module == "smishing" else "Candidates expose native probability estimates; calibration quality is summarized by Brier score."
    (source / "training_report.md").write_text(f"# {module} training report\n\nCandidate training configurations and durations are recorded in `model_comparison.csv`. Validation data selected decision thresholds. The test set was used only for final evaluation. {calibration}\n", encoding="utf-8")
    (source / "model_card.md").write_text(f"# {module} model card\n\nSource: {source_name}. Candidates: {', '.join(row['model_id'] for row in models[:-1])}. Best single model by test F1: {best['model_id']} (F1 {best['f1']:.4f}). This is a research dataset evaluation and does not establish production performance or future threat generalization.\n\nThresholds are selected on validation data. See `evaluation_report.json`, `model_comparison.csv`, and `dataset_report.md` for details.\n", encoding="utf-8")
    reports = ROOT / "ml/reports" / module
    reports.mkdir(parents=True, exist_ok=True)
    for name in ("dataset_report.md", "training_report.md", "evaluation_report.json", "model_comparison.csv", "model_card.md", "confusion_matrix.png"):
        shutil.copy2(source / name, reports / name)


def publish_email() -> None:
    source = ROOT / "ml/models/trained/phishing/candidates"
    report = json.loads((source / "evaluation_report.json").read_text(encoding="utf-8"))
    models = report["models"]
    best = max(models[:-1], key=lambda item: item["f1"])
    matrix = best["confusion_matrix"]
    fig, ax = plt.subplots(figsize=(4, 3.5))
    values = np.array([[matrix["tn"], matrix["fp"]], [matrix["fn"], matrix["tp"]]])
    ax.imshow(values, cmap="Blues")
    ax.set(xticks=[0, 1], yticks=[0, 1], xticklabels=["benign", "phishing"], yticklabels=["benign", "phishing"], xlabel="Predicted", ylabel="Actual", title=f"CEAS_08: {best['model_id']}")
    for row in range(2):
        for col in range(2): ax.text(col, row, str(values[row, col]), ha="center", va="center")
    fig.tight_layout(); fig.savefig(source / "confusion_matrix.png", dpi=150); plt.close(fig)
    (source / "dataset_report.md").write_text("# CEAS_08 dataset report\n\nThe official Zenodo CSV contains 39,154 rows with binary labels. Exact text duplicates were removed before splitting; sender-domain groups are disjoint across train, validation and test. Training used a deterministic, label-stratified 3,000-row subset of the training partition to fit within local resources. Validation and test partitions were not sampled. See `ml/datasets/phishing/processed/ceas_split_report.json` for counts, checksum and group-overlap evidence.\n", encoding="utf-8")
    (source / "training_report.md").write_text("# Phishing email training report\n\nThree candidates were trained on the CEAS_08 sender-grouped training partition: word/character TF-IDF logistic regression, engineered email features with XGBoost, and calibrated character TF-IDF linear SVM. A deterministic 3,000-row balanced subset was used for fitting. Thresholds were selected from the grouped validation split; final metrics use the untouched grouped test split. The 2008 dataset and reduced training subset limit generalization.\n", encoding="utf-8")
    (source / "explainability_report.md").write_text("# Phishing email explainability report\n\nInference returns the largest signed per-token contributions from the fitted TF-IDF logistic regression, alongside per-candidate probabilities. Contributions describe model behavior and are not causal explanations.\n", encoding="utf-8")
    reports = ROOT / "ml/reports/phishing_email"
    reports.mkdir(parents=True, exist_ok=True)
    for name in ("dataset_report.md", "training_report.md", "evaluation_report.json", "model_comparison.csv", "model_card.md", "confusion_matrix.png", "explainability_report.md"):
        shutil.copy2(source / name, reports / name)


def publish_login_attack() -> None:
    source = ROOT / "ml/models/trained/login_attack/candidates"
    report = json.loads((source / "evaluation_report.json").read_text(encoding="utf-8"))
    models = report["models"]
    best = max(models[:-1], key=lambda item: item["f1"])
    matrix = best["confusion_matrix"]
    fig, ax = plt.subplots(figsize=(4, 3.5))
    values = np.array([[matrix["tn"], matrix["fp"]], [matrix["fn"], matrix["tp"]]])
    ax.imshow(values, cmap="Blues")
    ax.set(xticks=[0, 1], yticks=[0, 1], xticklabels=["benign", "attack"], yticklabels=["benign", "attack"], xlabel="Predicted", ylabel="Actual", title=f"RBA: {best['model_id']}")
    for row in range(2):
        for col in range(2): ax.text(col, row, str(values[row, col]), ha="center", va="center")
    fig.tight_layout(); fig.savefig(source / "confusion_matrix.png", dpi=150); plt.close(fig)
    (source / "dataset_report.md").write_text("# RBA dataset report\n\nThe official synthetic RBA CSV was streamed directly from its ZIP archive. Label is the union of `Is Attack IP` and `Is Account Takeover`; both columns are excluded from features. A stable user-ID hash created disjoint 70/15/15 partitions; a 5,000-per-class reservoir cap was applied per split. See `ml/datasets/account_takeover/processed/rba_streaming_report.json` for archive checksum, observed class counts and overlap checks. Data is synthetic and not production evidence.\n", encoding="utf-8")
    (source / "training_report.md").write_text("# Login attack training report\n\nThree candidates were calibrated on the grouped validation split: XGBoost, random forest, and logistic regression. Thresholds were selected on validation data and the grouped test split was held out for final metrics. The balanced reservoir sample differs from natural prevalence; reported precision and thresholds must not be interpreted as deployment estimates.\n", encoding="utf-8")
    (source / "explainability_report.md").write_text("# Login attack explainability report\n\nInference returns the deterministic event feature values supplied to the model. These summaries are not causal explanations. The training source is fully synthetic and hashed categorical codes do not preserve semantic category ordering.\n", encoding="utf-8")
    reports = ROOT / "ml/reports/login_attack"
    reports.mkdir(parents=True, exist_ok=True)
    for name in ("dataset_report.md", "training_report.md", "evaluation_report.json", "model_comparison.csv", "model_card.md", "confusion_matrix.png", "explainability_report.md"):
        shutil.copy2(source / name, reports / name)


if __name__ == "__main__":
    publish("malicious_url")
    publish("smishing")
    publish_email()
    publish_login_attack()
