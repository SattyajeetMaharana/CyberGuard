"""Safely unpack public email corpora and prepare provenance-aware rows."""

from __future__ import annotations

import hashlib
import json
import mailbox
import re
import tarfile
from email import policy
from email.parser import BytesParser
from email.utils import parseaddr
from pathlib import Path, PurePosixPath

import pandas as pd
from sklearn.model_selection import GroupShuffleSplit

from ml.training.prepare_public_datasets import _group_splits

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "ml/datasets/phishing/raw"


def safe_extract_bz2(archive: Path, destination: Path, max_total_bytes: int = 100 * 1024 * 1024) -> dict:
    destination.mkdir(parents=True, exist_ok=True)
    total = 0
    extracted = []
    with tarfile.open(archive, "r:bz2") as tar:
        members = tar.getmembers()
        if len(members) > 10000: raise ValueError("archive contains too many entries")
        for member in members:
            relative = PurePosixPath(member.name)
            if relative.is_absolute() or any(part in {"..", ""} for part in relative.parts): raise ValueError(f"unsafe archive path: {member.name}")
            if member.isdir():
                (destination / Path(*relative.parts)).mkdir(parents=True, exist_ok=True)
                continue
            if not member.isfile(): raise ValueError(f"unsupported archive member type: {member.name}")
            total += member.size
            if total > max_total_bytes: raise ValueError("archive uncompressed size exceeds limit")
            target = destination.joinpath(*relative.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            source = tar.extractfile(member)
            if source is None: raise ValueError(f"cannot read archive member: {member.name}")
            with source, target.open("wb") as output:
                remaining = member.size
                while remaining:
                    chunk = source.read(min(1024 * 1024, remaining))
                    if not chunk: raise ValueError(f"truncated member: {member.name}")
                    output.write(chunk); remaining -= len(chunk)
            extracted.append({"path": str(target.relative_to(RAW)), "size_bytes": member.size})
    return {"archive": archive.name, "archive_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(), "files_extracted": len(extracted), "uncompressed_bytes": total, "files": extracted}


def parse_eml(path: Path) -> str:
    message = BytesParser(policy=policy.default).parsebytes(path.read_bytes())
    parts = [str(message.get(name, "")) for name in ("Subject", "From", "Reply-To", "Return-Path")]
    body = message.get_body(preferencelist=("plain", "html"))
    if body is not None:
        try: parts.append(body.get_content())
        except (LookupError, UnicodeError): parts.append(body.get_payload(decode=True).decode("utf-8", errors="replace"))
    return "\n".join(parts).strip()


def extract_spamassassin() -> dict:
    base = RAW / "spamassassin"
    archives = (("20030228_easy_ham.tar.bz2", "easy_ham", 0), ("20030228_spam.tar.bz2", "spam", 1))
    outcomes = []
    rows = []
    parse_errors = 0
    empty_messages = 0
    extracted_file_count = 0
    for filename, folder, label in archives:
        archive = base / filename
        if not archive.is_file(): raise FileNotFoundError(archive)
        target = base / "extracted" / folder
        outcomes.append(safe_extract_bz2(archive, target))
        for path in target.rglob("*"):
            if path.is_file():
                extracted_file_count += 1
                try: text = parse_eml(path)
                except Exception:
                    parse_errors += 1
                    continue
                if text: rows.append({"text": text, "label": label, "source": "spamassassin", "source_class": folder})
                else: empty_messages += 1
    frame = pd.DataFrame(rows).drop_duplicates(["text", "label"]).reset_index(drop=True)
    output = base / "processed_spamassassin.csv"
    frame.to_csv(output, index=False)
    report = {"dataset": "Apache SpamAssassin public corpus", "source": "Apache SpamAssassin official corpus", "archive_manifests": [{key: value for key, value in item.items() if key != "files"} for item in outcomes], "extracted_regular_files": extracted_file_count, "parse_errors": parse_errors, "empty_messages": empty_messages, "parsed_unique_messages": len(frame), "duplicate_messages_removed": len(rows) - len(frame), "label_counts": {str(k): int(v) for k, v in frame.label.value_counts().items()}, "interpretation": "general spam versus ham, not phishing-specific labels", "message_text_copyright": "original sender copyright remains according to corpus README", "processed_file": str(output.relative_to(ROOT))}
    (base / "validation_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def prepare_nazario(files: list[Path]) -> dict:
    rows = []
    for path in files:
        box = mailbox.mbox(path, create=False)
        for message in box:
            try:
                payload = message.as_bytes(policy=policy.default)
                parsed = BytesParser(policy=policy.default).parsebytes(payload)
                body = parsed.get_body(preferencelist=("plain", "html"))
                text = "\n".join([str(parsed.get("Subject", "")), str(parsed.get("From", "")), body.get_content() if body else ""])
            except Exception:
                continue
            if text.strip(): rows.append({"text": text, "label": 1, "source": "nazario", "source_file": path.name, "message_id": str(message.get("Message-ID", ""))})
    frame = pd.DataFrame(rows)
    if frame.empty: raise ValueError("no parseable Nazario messages found")
    frame["content_hash"] = frame["text"].map(lambda value: hashlib.sha256(value.encode("utf-8", errors="replace")).hexdigest())
    before = len(frame)
    frame = frame.drop_duplicates("content_hash").reset_index(drop=True)
    target = RAW / "nazario" / "processed_nazario.csv"
    frame.to_csv(target, index=False)
    report = {"dataset": "Nazario phishing corpus", "source": "official Nazario corpus index", "files": [{"name": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "size_bytes": path.stat().st_size} for path in files], "parsed_messages_before_dedup": before, "unique_messages": len(frame), "label": "phishing", "duplicates_removed": before - len(frame), "personal_data_note": "later mailbox files are not anonymized; local processing only"}
    (RAW / "nazario" / "validation_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def prepare_email_splits() -> dict:
    from ml.training.prepare_public_datasets import _group_splits
    spam_path = RAW / "spamassassin" / "processed_spamassassin.csv"
    nazario_path = RAW / "nazario" / "processed_nazario.csv"
    if not spam_path.is_file() or not nazario_path.is_file():
        raise FileNotFoundError("validated SpamAssassin and Nazario processed files are required")
    spam = pd.read_csv(spam_path)
    ham = spam[spam["source_class"] == "easy_ham"][["text"]].assign(label=0, source="spamassassin_easy_ham")
    phish = pd.read_csv(nazario_path)[["text"]].assign(label=1, source="nazario")
    frame = pd.concat([ham, phish], ignore_index=True)
    frame["content_hash"] = frame["text"].map(lambda value: hashlib.sha256(str(value).encode("utf-8", errors="replace")).hexdigest())
    label_counts = frame.groupby("content_hash")["label"].nunique()
    conflicts = set(label_counts[label_counts > 1].index)
    frame = frame[~frame["content_hash"].isin(conflicts)].drop_duplicates("content_hash").reset_index(drop=True)
    def sender_group(text, digest):
        match = re.search(r"(?im)^From:\s*(.+)$", str(text))
        address = parseaddr(match.group(1))[1] if match else ""
        if "@" in address: return address.rsplit("@", 1)[-1].lower().strip(" >.")
        return "unknown:" + digest
    frame["group"] = [sender_group(text, digest) for text, digest in zip(frame.text, frame.content_hash)]
    train, validation, test = _group_splits(frame, frame["group"], seed=42)
    destination = ROOT / "ml/datasets/phishing/processed"
    destination.mkdir(parents=True, exist_ok=True)
    for name, split in (("train", train), ("validation", validation), ("test", test)):
        split[["text", "label", "source", "content_hash", "group"]].to_csv(destination / f"email_{name}.csv", index=False)
    report = {"dataset": "Nazario phishing positives + SpamAssassin easy-ham negatives", "class_scope": "phishing versus historical ham; SpamAssassin spam excluded because it is not labelled phishing", "source_rows": {"nazario": int(len(phish)), "easy_ham": int(len(ham))}, "conflicting_content_hashes_removed": len(conflicts), "clean_unique_rows": len(frame), "split_strategy": "sender-domain grouped holdout; fallback to per-message hash for missing sender; seed 42", "group_overlaps": {"train_validation": len(set(train.group) & set(validation.group)), "train_test": len(set(train.group) & set(test.group)), "validation_test": len(set(validation.group) & set(test.group))}, "split_rows": {"train": len(train), "validation": len(validation), "test": len(test)}, "label_counts": {name: {str(k): int(v) for k, v in split.label.value_counts().items()} for name, split in (("train", train), ("validation", validation), ("test", test))}, "limitations": ["labels are strongly associated with dataset source", "Nazario later mailboxes include personal data", "SpamAssassin corpus is old and ham-only negatives do not model contemporary legitimate email"]}
    (destination / "email_split_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def prepare_ceas_splits() -> dict:
    """Prepare the labelled CEAS_08 phishing/legitimate corpus with sender grouping."""
    source = RAW / "CEAS_08.csv"
    frame = pd.read_csv(source, usecols=["sender", "subject", "body", "label"])
    frame = frame.dropna(subset=["label"]).copy()
    frame["label"] = pd.to_numeric(frame["label"], errors="raise").astype(int)
    if not set(frame["label"].unique()).issubset({0, 1}):
        raise ValueError("CEAS_08 has labels outside the expected binary range")
    frame["text"] = frame[["subject", "sender", "body"]].fillna("").astype(str).agg("\n".join, axis=1)
    frame["content_hash"] = frame["text"].map(lambda value: hashlib.sha256(value.encode("utf-8", errors="replace")).hexdigest())
    before = len(frame)
    frame = frame.drop_duplicates("content_hash").reset_index(drop=True)
    frame["group"] = [sender_group(sender, digest) for sender, digest in zip(frame["sender"], frame["content_hash"])]
    train, validation, test = _group_splits(frame, frame["group"], seed=42)
    destination = ROOT / "ml/datasets/phishing/processed"
    destination.mkdir(parents=True, exist_ok=True)
    for name, split in (("train", train), ("validation", validation), ("test", test)):
        split[["text", "label", "content_hash", "group"]].to_csv(destination / f"ceas_{name}.csv", index=False)
    groups = {name: set(split.group) for name, split in (("train", train), ("validation", validation), ("test", test))}
    report = {"dataset": "CEAS_08", "source": "Zenodo record 8339691", "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(), "source_rows": before, "duplicate_rows_removed": before-len(frame), "clean_rows": len(frame), "label_counts": {str(k): int(v) for k,v in frame.label.value_counts().items()}, "split_rows": {name: len(split) for name,split in (("train",train),("validation",validation),("test",test))}, "group_overlaps": {"train_validation": len(groups["train"] & groups["validation"]), "train_test": len(groups["train"] & groups["test"]), "validation_test": len(groups["validation"] & groups["test"])}, "split_strategy": "sender-domain grouped holdout; seed 42"}
    (destination / "ceas_split_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def sender_group(sender: str, digest: str) -> str:
    address = parseaddr(str(sender))[1]
    return address.rsplit("@", 1)[-1].lower().strip(" >.") if "@" in address else "unknown:" + digest


if __name__ == "__main__":
    print(json.dumps(prepare_ceas_splits(), indent=2))
