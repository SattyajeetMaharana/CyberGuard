"""Safely stream EMBER 2017 JSONL features from its verified tar.bz2 archive."""
from __future__ import annotations

import hashlib
import json
import random
import re
import tarfile
from pathlib import Path, PurePosixPath

import pandas as pd

from ml.training.prepare_rba_dataset import stable_code

ROOT = Path(__file__).resolve().parents[2]
ARCHIVE = ROOT / "ml/datasets/malicious_file/raw/ember_dataset.tar.bz2"
OUT = ROOT / "ml/datasets/malicious_file/processed"
EXPECTED_SHA256 = "a5603de2f34f02ab6e21df7a0f97ec4ac84ddc65caee33fb610093dd6f9e1df9"
CAPS = {"train": 15000, "validation": 5000, "test": 10000}
FEATURES = ["log_size", "log_vsize", "has_debug", "exports", "imports", "has_relocations", "has_resources", "has_signature", "has_tls", "symbols", "machine", "coff_timestamp", "characteristics", "subsystem", "dll_characteristics", "section_count", "section_entropy_mean", "section_entropy_max", "section_size_total", "section_exec_count", "section_write_count", "string_count", "string_avg_length", "string_entropy", "string_urls", "string_paths", "string_registry", "byteentropy_mean", "histogram_entropy", "import_hash", "general_hash"]


def summarize(record: dict) -> dict[str, float]:
    general = record.get("general") or {}
    header = record.get("header") or {}
    coff = header.get("coff") or {}
    optional = header.get("optional") or {}
    sections = record.get("section") or {}
    strings = record.get("strings") or {}
    section_rows = sections.get("sections") if isinstance(sections.get("sections"), list) else []
    section_entropy = sections.get("entropy") if isinstance(sections.get("entropy"), list) else [item.get("entropy", 0) for item in section_rows]
    section_sizes = sections.get("size") if isinstance(sections.get("size"), list) else [item.get("size", 0) for item in section_rows]
    section_props = [item.get("props", []) for item in section_rows if isinstance(item, dict)]
    section_characteristics = sections.get("props") if isinstance(sections.get("props"), dict) else {}
    if section_props:
        section_characteristics = {"exec": sum("MEM_EXECUTE" in props for props in section_props), "writable": sum("MEM_WRITE" in props for props in section_props)}
    byteentropy = record.get("byteentropy") or []
    histogram = record.get("histogram") or []
    import_names = record.get("imports") or {}
    def numeric(value, default=0.0):
        try:
            return float(value)
        except (TypeError, ValueError):
            return float(stable_code(value, 1_000_000)) if isinstance(value, (str, list, dict)) else float(default)
    coff_chars = coff.get("characteristics", 0) or 0
    dll_chars = optional.get("dll_characteristics", 0) or 0
    values = {
        "log_size": __import__("math").log1p(max(0, float(general.get("size", 0) or 0))),
        "log_vsize": __import__("math").log1p(max(0, float(general.get("vsize", 0) or 0))),
        "has_debug": float(bool(general.get("has_debug", False))), "exports": float(general.get("exports", 0) or 0), "imports": float(general.get("imports", 0) or 0),
        "has_relocations": float(bool(general.get("has_relocations", False))), "has_resources": float(bool(general.get("has_resources", False))), "has_signature": float(bool(general.get("has_signature", False))), "has_tls": float(bool(general.get("has_tls", False))), "symbols": float(general.get("symbols", 0) or 0),
        "machine": numeric(coff.get("machine", 0)), "coff_timestamp": numeric(coff.get("timestamp", 0)), "characteristics": numeric(coff_chars), "subsystem": numeric(optional.get("subsystem", 0)), "dll_characteristics": numeric(dll_chars),
        "section_count": float(len(section_rows) or len(section_entropy) or numeric(sections.get("entry", 0))), "section_entropy_mean": sum(map(numeric, section_entropy)) / max(1, len(section_entropy)), "section_entropy_max": max(map(numeric, section_entropy), default=0.0), "section_size_total": float(sum(map(numeric, section_sizes))),
        "section_exec_count": float(section_characteristics.get("exec", 0) or 0), "section_write_count": float(section_characteristics.get("writable", 0) or 0),
        "string_count": numeric(strings.get("numstrings", 0)), "string_avg_length": numeric(strings.get("avlength", 0)), "string_entropy": numeric(strings.get("entropy", 0)), "string_urls": numeric(strings.get("urls", 0)), "string_paths": numeric(strings.get("paths", 0)), "string_registry": numeric(strings.get("registry", 0)),
        "byteentropy_mean": sum(map(numeric, byteentropy)) / max(1, len(byteentropy)), "histogram_entropy": sum(map(numeric, histogram)),
        "import_hash": float(stable_code("|".join(sorted(map(str, import_names.keys()))), 1_000_000)), "general_hash": float(stable_code(json.dumps(general, sort_keys=True), 1_000_000)),
    }
    return values


def _add_reservoir(reservoirs, seen, split: str, label: int, row: dict, rng: random.Random) -> None:
    key = (split, label)
    seen[key] = seen.get(key, 0) + 1
    cap = CAPS[split]
    values = reservoirs.setdefault(key, [])
    if len(values) < cap:
        values.append(row)
    else:
        replacement = rng.randrange(seen[key])
        if replacement < cap:
            values[replacement] = row


def prepare(archive_path: Path = ARCHIVE, output_dir: Path = OUT, expected_sha256: str = EXPECTED_SHA256) -> dict:
    archive_path, output_dir = Path(archive_path), Path(output_dir)
    if not archive_path.is_file():
        raise FileNotFoundError(f"EMBER archive missing: {archive_path}")
    digest = hashlib.sha256()
    with archive_path.open("rb") as source:
        for block in iter(lambda: source.read(4 * 1024 * 1024), b""):
            digest.update(block)
    actual_hash = digest.hexdigest()
    if expected_sha256 and actual_hash.lower() != expected_sha256.lower():
        raise ValueError(f"EMBER archive SHA-256 mismatch: {actual_hash}")
    output_dir.mkdir(parents=True, exist_ok=True)
    reservoirs: dict[tuple[str, int], list[dict]] = {}
    seen: dict[tuple[str, int], int] = {}
    rng = random.Random(42)
    members = []
    rows_seen = {"train": 0, "test": 0, "unlabelled": 0}
    parsed_rows = 0
    with tarfile.open(archive_path, mode="r|bz2") as archive:
        for member in archive:
            relative = PurePosixPath(member.name)
            if relative.is_absolute() or any(part in {"..", ""} for part in relative.parts):
                raise ValueError(f"unsafe EMBER archive path: {member.name}")
            if member.isdir():
                continue
            if not member.isfile():
                raise ValueError(f"unsupported EMBER archive entry: {member.name}")
            normalized = relative.as_posix()
            if not (re.fullmatch(r"ember/train_features_\d+\.jsonl", normalized) or normalized == "ember/test_features.jsonl" or normalized == "ember/ember_model_2017.txt"):
                raise ValueError(f"unexpected EMBER archive member: {normalized}")
            members.append({"name": normalized, "size_bytes": member.size})
            if normalized.endswith("ember_model_2017.txt"):
                continue
            handle = archive.extractfile(member)
            if handle is None:
                raise ValueError(f"cannot read EMBER member: {normalized}")
            source_split = "test" if normalized.endswith("test_features.jsonl") else "train"
            with handle:
                labelled_counts = {0: 0, 1: 0}
                for line in handle:
                    try:
                        record = json.loads(line)
                        parsed_rows += 1
                        label = int(record.get("label", -1))
                        if label not in (0, 1):
                            rows_seen["unlabelled"] += 1
                            continue
                        labelled_counts[label] += 1
                        digest_key = str(record.get("sha256", "")) or hashlib.sha256(line).hexdigest()
                        if source_split == "test":
                            split = "test"
                        else:
                            split = "validation" if int(hashlib.sha256(digest_key.encode()).hexdigest()[:8], 16) % 10 == 0 else "train"
                        row = summarize(record)
                        row["label"] = label
                        _add_reservoir(reservoirs, seen, split, label, row, rng)
                        rows_seen[source_split] += 1
                        if parsed_rows % 100_000 == 0:
                            print(json.dumps({"parsed_jsonl_rows": parsed_rows, "source_labelled_rows": rows_seen, "members_completed": len(members)}), flush=True)
                    except (ValueError, TypeError, json.JSONDecodeError, OverflowError):
                        continue
                print(json.dumps({"completed_member": normalized, "labelled_counts": labelled_counts, "rows_seen": rows_seen}), flush=True)
    results = {}
    for split in ("train", "validation", "test"):
        frame = pd.DataFrame(reservoirs.get((split, 0), []) + reservoirs.get((split, 1), []))
        if frame.empty or frame["label"].nunique() != 2:
            raise ValueError(f"EMBER {split} split does not contain both classes; sampled={ {str(label): len(reservoirs.get((split, label), [])) for label in (0, 1)} }; seen={ {str(label): seen.get((split, label), 0) for label in (0, 1)} }; members={members}; source_rows={rows_seen}")
        frame = frame.sample(frac=1, random_state=42).reset_index(drop=True)
        frame[FEATURES + ["label"]].to_csv(output_dir / f"{split}.csv", index=False)
        results[split] = {"rows": len(frame), "labels": {str(k): int(v) for k, v in frame["label"].value_counts().items()}, "source_labelled_rows_seen": {str(label): seen.get((split, label), 0) for label in (0, 1)}, "reservoir_cap_per_class": CAPS[split]}
    report = {"dataset": "EMBER 2017 feature version 1", "source": "official Elastic EMBER release", "archive_sha256": actual_hash, "expected_sha256": expected_sha256, "archive_members": members, "label_mapping": {"0": "benign", "1": "malicious", "-1": "unlabelled; excluded"}, "source_rows_seen": rows_seen, "split_method": "official train/test file separation; SHA-256 grouped 90/10 train/validation split", "splits": results, "warnings": ["Features are static PE metadata only; no executable files are present or run.", "Reservoir caps bound local memory and balance classes.", "Dataset is historical and research-oriented; it does not establish current production detection."]}
    (output_dir / "ember_preparation_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    print(json.dumps(prepare(), indent=2))
