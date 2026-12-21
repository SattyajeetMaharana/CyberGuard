"""Validate split schemas, labels, and exact-record overlap before training."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd


def validate_splits(paths: dict[str, Path], target: str) -> dict:
    frames = {name: pd.read_csv(path) for name, path in paths.items()}
    columns = list(frames["train"].columns)
    if target not in columns:
        raise ValueError(f"target column not found: {target}")
    report = {"splits": {}, "pairwise_overlap": {}}
    for name, frame in frames.items():
        if list(frame.columns) != columns:
            raise ValueError(f"column mismatch in {name}")
        if frame.empty or frame.isna().any().any():
            raise ValueError(f"empty split or missing values in {name}")
        labels = sorted(frame[target].dropna().unique().tolist())
        if len(labels) != 2:
            raise ValueError(f"expected two labels in {name}, got {labels}")
        report["splits"][name] = {"rows": len(frame), "label_counts": {str(k): int(v) for k, v in frame[target].value_counts().items()}, "exact_duplicate_rows": int(frame.duplicated().sum())}
    feature_columns = [column for column in columns if column != target]
    for left, right in (("train", "validation"), ("train", "test"), ("validation", "test")):
        # Only identical complete source records prove overlap. Feature-only
        # collisions are reported separately because different raw inputs can
        # legitimately map to the same engineered vector.
        left_records = set(map(tuple, frames[left][columns].itertuples(index=False, name=None)))
        right_records = set(map(tuple, frames[right][columns].itertuples(index=False, name=None)))
        feature_left = set(map(tuple, frames[left][feature_columns].itertuples(index=False, name=None)))
        feature_right = set(map(tuple, frames[right][feature_columns].itertuples(index=False, name=None)))
        report["pairwise_overlap"][f"{left}_{right}"] = {"exact_full_record_overlap": len(left_records & right_records), "feature_vector_overlap": len(feature_left & feature_right), "raw_identity_available": False}
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--train", type=Path, required=True)
    parser.add_argument("--validation", type=Path, required=True)
    parser.add_argument("--test", type=Path, required=True)
    parser.add_argument("--target", default="label")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = validate_splits({"train": args.train, "validation": args.validation, "test": args.test}, args.target)
    rendered = json.dumps(report, indent=2)
    print(rendered)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
