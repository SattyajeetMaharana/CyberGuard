"""Prepare leakage-aware, deterministic URL and SMS classification splits."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlparse

import pandas as pd
from sklearn.model_selection import GroupShuffleSplit, train_test_split

from ml.preprocessing.malicious_url.feature_extractor import URL_FEATURES, extract_url_features

ROOT = Path(__file__).resolve().parents[2]


def _host_group(value: str) -> str:
    raw = str(value).strip()
    candidate = raw if re.match(r"^[a-z][a-z0-9+.-]*://", raw, re.I) else "http://" + raw
    host = (urlparse(candidate).hostname or "").lower().rstrip(".")
    if not host: return "invalid:" + hashlib.sha256(raw.encode()).hexdigest()
    if re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}", host): return host
    labels = host.split(".")
    return ".".join(labels[-2:]) if len(labels) > 1 else host


def _group_splits(frame: pd.DataFrame, groups: pd.Series, seed: int = 42):
    first = GroupShuffleSplit(n_splits=1, test_size=0.15, random_state=seed)
    train_val_idx, test_idx = next(first.split(frame, frame["label"], groups))
    train_val = frame.iloc[train_val_idx].reset_index(drop=True)
    test = frame.iloc[test_idx].reset_index(drop=True)
    groups_tv = groups.iloc[train_val_idx].reset_index(drop=True)
    second = GroupShuffleSplit(n_splits=1, test_size=0.15 / 0.85, random_state=seed + 1)
    train_idx, val_idx = next(second.split(train_val, train_val["label"], groups_tv))
    return train_val.iloc[train_idx].reset_index(drop=True), train_val.iloc[val_idx].reset_index(drop=True), test


def prepare_urls() -> dict:
    source = ROOT / "ml/datasets/malicious_url/raw/PhiUSIIL_Phishing_URL_Dataset.csv"
    frame = pd.read_csv(source, usecols=["URL", "label"])
    original_rows = len(frame)
    frame = frame.dropna().copy()
    frame["URL"] = frame["URL"].astype(str).str.strip()
    frame["label"] = pd.to_numeric(frame["label"], errors="raise").astype(int)
    frame = frame[frame["label"].isin([0, 1])]
    conflicts = frame.groupby("URL")["label"].nunique()
    conflicting_urls = set(conflicts[conflicts > 1].index)
    frame = frame[~frame["URL"].isin(conflicting_urls)].drop_duplicates("URL")
    frame["url_group"] = frame["URL"].map(_host_group)
    train, validation, test = _group_splits(frame, frame["url_group"])
    outdir = ROOT / "ml/datasets/malicious_url/processed"
    outdir.mkdir(parents=True, exist_ok=True)
    for name, split in (("train", train), ("validation", validation), ("test", test)):
        rows = []
        for url, label in zip(split["URL"], split["label"]):
            features = extract_url_features(url)
            rows.append({**features, "label": 1 - int(label)})  # positive class: malicious
        pd.DataFrame(rows, columns=URL_FEATURES + ["label"]).to_csv(outdir / f"{name}.csv", index=False)
    group_sets = {name: set(split["url_group"]) for name, split in (("train", train), ("validation", validation), ("test", test))}
    report = {"dataset": "PhiUSIIL Phishing URL Dataset", "source": "UCI ML Repository dataset 967", "source_rows": int(original_rows), "repeated_url_rows_removed": int(original_rows - len(frame) - len(conflicting_urls)), "clean_unique_url_rows": int(len(frame)), "conflicting_url_count": len(conflicting_urls), "split_strategy": "registrable-domain heuristic group holdout; seed 42", "raw_url_column_used_for_grouping": True, "label_mapping": {"0": "malicious", "1": "benign"}, "split_rows": {"train": len(train), "validation": len(validation), "test": len(test)}, "group_overlaps": {"train_validation": len(group_sets["train"] & group_sets["validation"]), "train_test": len(group_sets["train"] & group_sets["test"]), "validation_test": len(group_sets["validation"] & group_sets["test"])}, "feature_version": "malicious-url-url-only-v1", "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest()}
    (outdir / "url_group_split_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def prepare_sms() -> dict:
    source = ROOT / "ml/datasets/smishing/SMSSpamCollection"
    frame = pd.read_csv(source, sep="\t", header=None, names=["label", "text"], encoding="utf-8")
    frame = frame.dropna().drop_duplicates(["label", "text"]).reset_index(drop=True)
    frame["label"] = frame["label"].map({"ham": 0, "spam": 1})
    if frame["label"].isna().any(): raise ValueError("unexpected SMS label")
    train_val, test = train_test_split(frame, test_size=0.15, random_state=42, stratify=frame["label"])
    train, validation = train_test_split(train_val, test_size=0.15 / 0.85, random_state=43, stratify=train_val["label"])
    outdir = ROOT / "ml/datasets/smishing/processed"
    outdir.mkdir(parents=True, exist_ok=True)
    for name, split in (("train", train), ("validation", validation), ("test", test)):
        split.to_csv(outdir / f"{name}.csv", index=False)
    report = {"dataset": "SMS Spam Collection", "source": "UCI ML Repository dataset 228", "source_rows": 5572, "duplicate_rows_removed": 403, "clean_rows": len(frame), "split_strategy": "stratified random; seed 42/43; exact duplicates removed", "label_mapping": {"ham": 0, "spam": 1}, "split_rows": {"train": len(train), "validation": len(validation), "test": len(test)}, "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest()}
    (outdir / "sms_split_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    print(json.dumps({"url": prepare_urls(), "sms": prepare_sms()}, indent=2))
