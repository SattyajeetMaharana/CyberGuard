from pathlib import Path
import io
import tarfile

import pytest

from ml.common.default_registry import build_default_registry
from ml.common.ensemble import hard_vote, optimize_threshold, soft_vote
from ml.common.calibration import calibrate_prefit
from ml.common.module_registry import ModuleOrchestrator
from ml.common.url_analysis import analyze_url_rules
from ml.training.prepare_email_dataset import safe_extract_bz2
from ml.training.prepare_rba_dataset import main as prepare_rba, stable_code
from ml.training.prepare_ember_dataset import prepare as prepare_ember
from sklearn.linear_model import LogisticRegression
import numpy as np


def test_registry_exposes_all_eight_modules_and_isolates_invalid_input():
    orchestrator = ModuleOrchestrator(build_default_registry())
    assert len(orchestrator.registry.available_modules()) == 8
    result = orchestrator.analyze("fraud_call", {})
    assert result.status == "partial"
    assert result.probability is None


def test_url_rules_are_offline_and_capture_high_risk_indicators():
    result = analyze_url_rules("http://192.0.2.1/login?verify=%2F")
    ids = {finding["rule_id"] for finding in result["findings"]}
    assert "url.ip_host" in ids
    assert "url.obfuscation" in ids
    assert result["host"] == "192.0.2.1"


def test_sms_reuses_shared_url_rules():
    result = ModuleOrchestrator(build_default_registry()).analyze(
        "smishing", {"text": "Verify your account now: https://bit.ly/example"}
    )
    ids = {finding.rule_id for finding in result.rule_findings}
    assert "sms.credential_request" in ids
    assert "url.shortener" in ids


def test_qr_payload_is_classified_without_opening_url():
    result = ModuleOrchestrator(build_default_registry()).analyze(
        "qr_phishing", {"decoded_payload": "https://example.test/"}
    )
    assert result.metadata["url_opened"] is False


def test_qr_image_is_decoded_without_opening_destination(tmp_path: Path):
    import cv2
    encoder = cv2.QRCodeEncoder_create()
    image = encoder.encode("https://bit.ly/example")
    image = cv2.copyMakeBorder(image, 16, 16, 16, 16, cv2.BORDER_CONSTANT, value=255)
    image = cv2.resize(image, None, fx=8, fy=8, interpolation=cv2.INTER_NEAREST)
    sample = tmp_path / "code.png"
    assert cv2.imwrite(str(sample), image)
    result = ModuleOrchestrator(build_default_registry()).analyze(
        "qr_phishing", {"path": str(sample)}
    )
    assert result.metadata["decoded_payload"].startswith("https://bit.ly")
    assert result.metadata["url_opened"] is False


def test_file_analyzer_hashes_without_executing(tmp_path: Path):
    sample = tmp_path / "sample.bin"
    sample.write_bytes(b"safe test content")
    result = ModuleOrchestrator(build_default_registry()).analyze(
        "malicious_file", {"path": str(sample)}
    )
    assert len(result.metadata["sha256"]) == 64
    assert result.metadata["content_executed"] is False


def test_archive_traversal_is_reported_without_extraction(tmp_path: Path):
    import zipfile
    sample = tmp_path / "bad.zip"
    with zipfile.ZipFile(sample, "w") as archive:
        archive.writestr("../escape.txt", "not extracted")
    result = ModuleOrchestrator(build_default_registry()).analyze(
        "malicious_file", {"path": str(sample)}
    )
    assert "file.archive_traversal" in {item.rule_id for item in result.rule_findings}
    assert not (tmp_path.parent / "escape.txt").exists()


def test_safe_tar_extraction_rejects_parent_traversal(tmp_path: Path):
    archive_path = tmp_path / "bad.tar.bz2"
    with tarfile.open(archive_path, "w:bz2") as archive:
        info = tarfile.TarInfo("../outside.txt")
        payload = b"blocked"
        info.size = len(payload)
        archive.addfile(info, io.BytesIO(payload))
    with pytest.raises(ValueError, match="unsafe archive path"):
        safe_extract_bz2(archive_path, tmp_path / "extract")


def test_ensemble_utilities_validate_and_aggregate():
    assert hard_vote([[0.9, 0.1], [0.8, 0.2], [0.3, 0.9]]).tolist() == [1, 0]
    assert soft_vote([[0.9, 0.1], [0.7, 0.3]]).tolist() == pytest.approx([0.8, 0.2])
    assert optimize_threshold([0, 1], [0.1, 0.9])["validation_f1"] == 1.0
    with pytest.raises(ValueError):
        soft_vote([[1.2]])


def test_prefit_calibration_uses_validation_data():
    X = np.array([[0.0], [0.2], [0.8], [1.0], [0.1], [0.9]])
    y = np.array([0, 0, 1, 1, 0, 1])
    model = LogisticRegression().fit(X, y)
    calibrated = calibrate_prefit(model, X, y)
    probabilities = calibrated.predict_proba(X)
    assert probabilities.shape == (len(X), 2)
    assert np.allclose(probabilities.sum(axis=1), 1.0)


def test_rba_streaming_preparation_keeps_user_groups_separate(tmp_path: Path):
    import pandas as pd
    import zipfile
    rows = []
    by_split = {"train": [], "validation": [], "test": []}
    index = 0
    while any(len(values) < 25 for values in by_split.values()):
        user = f"user-{index}"
        split_bucket = stable_code(user, 100)
        split = "train" if split_bucket < 70 else "validation" if split_bucket < 85 else "test"
        if len(by_split[split]) < 25:
            by_split[split].append(user)
        index += 1
    for users in by_split.values():
        for user in users:
            for label in (False, True):
                rows.append({"Login Timestamp": "2020-01-01 12:00:00", "User ID": user, "Round-Trip Time [ms]": 20, "Country": "US", "ASN": 1, "Browser Name and Version": "browser", "OS Name and Version": "os", "Device Type": "desktop", "Login Successful": not label, "Is Attack IP": label, "Is Account Takeover": label})
    archive_path = tmp_path / "rba.zip"
    csv_path = tmp_path / "rba-dataset.csv"
    pd.DataFrame(rows).to_csv(csv_path, index=False)
    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.write(csv_path, arcname="rba-dataset.csv")
    output = tmp_path / "out"
    report = prepare_rba(archive_path, output, cap_per_class_split=100)
    assert report["group_overlaps"] == {"train_validation": 0, "train_test": 0, "validation_test": 0}
    for split in ("train", "validation", "test"):
        frame = pd.read_csv(output / f"{split}.csv")
        assert frame["label"].nunique() == 2
        assert set(frame.columns) >= {"hour", "user_group", "label"}
        assert "attack_ip" not in frame.columns


def test_trained_login_predictor_and_registry_inference():
    event = {"timestamp": "2020-02-03T12:00:00Z", "login_successful": False, "country": "US", "asn": 29695, "rtt_ms": 30, "device": "mobile", "browser": "Firefox", "os": "iOS"}
    result = ModuleOrchestrator(build_default_registry()).analyze("login_attack", {"failed_attempts": 6, "success_count": 1, "event": event})
    assert result.status == "analyzed"
    assert result.model_predictions
    assert 0 <= result.probability <= 1


def test_ember_stream_preparation_checks_labels_and_splits_hashes(tmp_path: Path):
    import json
    def sample(digest, label):
        return {"sha256": digest, "label": label, "general": {"size": 1200, "vsize": 2300, "imports": 20}, "header": {"coff": {"machine": 332, "timestamp": 1}, "optional": {"subsystem": 3}}, "section": {"entry": 2, "size": [100, 200], "entropy": [4.0, 6.0], "props": {"exec": 1, "writable": 1}}, "strings": {"numstrings": 10, "avlength": 5, "entropy": 3.2, "urls": 1}, "histogram": [1, 2, 3], "byteentropy": [1, 2], "imports": {"KERNEL32.dll": ["CreateFileA"]}}
    train_lines = []
    by_label = {0: {"train": 0, "validation": 0}, 1: {"train": 0, "validation": 0}}
    index = 0
    while min(by_label[0].values()) < 4 or min(by_label[1].values()) < 4:
        digest = f"{index:064x}"
        label = index % 2
        split = "validation" if int(__import__("hashlib").sha256(digest.encode()).hexdigest()[:8], 16) % 10 == 0 else "train"
        if by_label[label][split] < 8:
            train_lines.append(json.dumps(sample(digest, label)))
            by_label[label][split] += 1
        index += 1
    test_lines = [json.dumps(sample(f"{index:064x}", label)) for label in (0, 1) for index in range(1000 + label * 20, 1020 + label * 20)]
    archive_path = tmp_path / "ember.tar.bz2"
    with tarfile.open(archive_path, "w:bz2") as archive:
        for name, content in (("ember/train_features_0.jsonl", "\n".join(train_lines) + "\n"), ("ember/test_features.jsonl", "\n".join(test_lines) + "\n")):
            data = content.encode()
            info = tarfile.TarInfo(name); info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    report = prepare_ember(archive_path, tmp_path / "processed", expected_sha256=None)
    assert report["splits"]["train"]["rows"] > 0
    assert report["splits"]["validation"]["rows"] > 0
    assert report["splits"]["test"]["rows"] == 40
