"""Stream the large RBA archive into bounded, user-disjoint model splits.

Only synthetic login metadata is read. No supplied archive scripts are run and
the 9 GB CSV is never expanded onto disk or loaded fully into memory.
"""
from __future__ import annotations

import hashlib
import json
import random
import zipfile
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
ARCHIVE = ROOT / "ml/datasets/account_takeover/raw/rba-dataset.zip"
OUT = ROOT / "ml/datasets/account_takeover/processed"
CAP_PER_CLASS_SPLIT = 5000
FEATURES = ["hour", "weekday", "login_success", "country_code", "asn", "rtt_ms", "device_code", "browser_code", "os_code"]
USECOLS = ["Login Timestamp", "User ID", "Round-Trip Time [ms]", "Country", "ASN", "Browser Name and Version", "OS Name and Version", "Device Type", "Login Successful", "Is Attack IP", "Is Account Takeover"]


def stable_code(value: object, buckets: int = 65536) -> int:
    digest = hashlib.blake2b(str(value).encode("utf-8", errors="replace"), digest_size=8).digest()
    return int.from_bytes(digest, "big") % buckets


def user_split(value: object) -> str:
    bucket = stable_code(value, 100)
    return "train" if bucket < 70 else "validation" if bucket < 85 else "test"


def boolean_column(series: pd.Series) -> pd.Series:
    return series.astype(str).str.strip().str.lower().map({"true": 1, "false": 0, "1": 1, "0": 0})


def main(archive_path: Path = ARCHIVE, output_dir: Path = OUT, cap_per_class_split: int = CAP_PER_CLASS_SPLIT) -> dict:
    archive_path = Path(archive_path)
    output_dir = Path(output_dir)
    if not archive_path.is_file():
        raise FileNotFoundError(f"RBA archive missing: {archive_path}")
    output_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(42)
    reservoirs: dict[tuple[str, int], list[dict]] = {(split, label): [] for split in ("train", "validation", "test") for label in (0, 1)}
    seen = {(split, label): 0 for split in ("train", "validation", "test") for label in (0, 1)}
    archive_hash = hashlib.sha256()
    started = time.perf_counter()
    # Hash in bounded blocks; do not read the archive into memory.
    with archive_path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            archive_hash.update(block)
    with zipfile.ZipFile(archive_path) as archive:
        member = "rba-dataset.csv"
        if member not in archive.namelist():
            raise ValueError("RBA archive is missing the expected CSV member")
        with archive.open(member) as raw:
            chunk_number = 0
            for chunk in pd.read_csv(raw, usecols=USECOLS, chunksize=100_000, low_memory=False):
                chunk_number += 1
                # RBA marks both attack-origin IP events and confirmed takeover
                # events. Define the event threat label as their union; exclude
                # both source flags from model inputs to prevent direct leakage.
                chunk["account_takeover"] = boolean_column(chunk["Is Account Takeover"])
                chunk["success"] = boolean_column(chunk["Login Successful"])
                chunk["attack"] = boolean_column(chunk["Is Attack IP"])
                chunk["label"] = ((chunk["account_takeover"] == 1) | (chunk["attack"] == 1)).astype(int)
                chunk["timestamp"] = pd.to_datetime(chunk["Login Timestamp"], errors="coerce", utc=True)
                chunk = chunk.dropna(subset=["account_takeover", "success", "attack", "timestamp", "User ID"])
                chunk["label"] = chunk["label"].astype(int)
                chunk["split"] = chunk["User ID"].map(user_split)
                chunk["rtt"] = pd.to_numeric(chunk["Round-Trip Time [ms]"], errors="coerce").fillna(-1).clip(-1, 600_000)
                chunk["asn_num"] = pd.to_numeric(chunk["ASN"], errors="coerce").fillna(-1).clip(-1, 10_000_000)
                for row in chunk.itertuples(index=False):
                    split, label = row.split, int(row.label)
                    key = (split, label)
                    seen[key] += 1
                    user_id = row[1]
                    record = {"hour": int(row.timestamp.hour), "weekday": int(row.timestamp.dayofweek), "login_success": int(row.success), "country_code": stable_code(row.Country, 2048), "asn": float(row.asn_num), "rtt_ms": float(row.rtt), "device_code": stable_code(row[7]), "browser_code": stable_code(row[5]), "os_code": stable_code(row[6]), "label": label, "user_group": hashlib.sha1(str(user_id).encode()).hexdigest()}
                    reservoir = reservoirs[key]
                    if len(reservoir) < cap_per_class_split:
                        reservoir.append(record)
                    else:
                        replacement = rng.randrange(seen[key])
                        if replacement < cap_per_class_split:
                            reservoir[replacement] = record
                if chunk_number % 10 == 0:
                    counts = {f"{split}/{label}": len(values) for (split, label), values in reservoirs.items()}
                    print(json.dumps({"chunks": chunk_number, "rows_scanned": sum(seen.values()), "reservoir_rows": counts, "elapsed_seconds": round(time.perf_counter() - started, 1)}), flush=True)
    outcomes = {}
    group_sets = {}
    for split in ("train", "validation", "test"):
        frame = pd.DataFrame(reservoirs[(split, 0)] + reservoirs[(split, 1)])
        if frame.empty or frame.label.nunique() < 2:
            raise ValueError(f"RBA split {split} does not contain both labels")
        frame = frame.sample(frac=1, random_state=42).reset_index(drop=True)
        frame[FEATURES + ["label", "user_group"]].to_csv(output_dir / f"{split}.csv", index=False)
        group_sets[split] = set(frame.user_group)
        outcomes[split] = {"rows": len(frame), "labels": {str(k): int(v) for k, v in frame.label.value_counts().items()}, "source_rows_seen": {str(label): seen[(split, label)] for label in (0, 1)}}
    report = {"dataset": "RBA synthetic authentication events", "source": "official das-group release", "archive_sha256": archive_hash.hexdigest(), "archive_member": "rba-dataset.csv", "archive_uncompressed_member_bytes": zipfile.ZipFile(archive_path).getinfo("rba-dataset.csv").file_size, "label_definition": "Is Attack IP OR Is Account Takeover; both source columns excluded from model features", "split_method": "stable User ID hash buckets (70/15/15); disjoint user groups", "reservoir_cap_per_split_and_class": cap_per_class_split, "split_results": outcomes, "group_overlaps": {"train_validation": len(group_sets["train"] & group_sets["validation"]), "train_test": len(group_sets["train"] & group_sets["test"]), "validation_test": len(group_sets["validation"] & group_sets["test"])}, "warnings": ["Dataset is fully synthetic and unsuitable as production evidence.", f"Reservoir sampling caps each split at {cap_per_class_split} records per class.", "Categorical values use deterministic hashed codes; group split uses user ID."]}
    (output_dir / "rba_streaming_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
