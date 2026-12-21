"""Deterministic analyzers for the target modules.

These return useful rule evidence even while a module's trained models or
external datasets are unavailable. They never fetch supplied URLs or execute
file content.
"""

from __future__ import annotations

import hashlib
import math
import re
import zipfile
from collections import Counter
from email import policy
from email.parser import Parser
from pathlib import Path
from typing import Any
from uuid import uuid4

from ml.common.module_contract import ModuleResult, ModelPrediction, RuleFinding
from ml.common.url_analysis import analyze_url_rules


def _result(module: str, label: str, findings: list[dict], metadata=None, error=None) -> ModuleResult:
    risk = min(100.0, sum({"low": 8, "medium": 18, "high": 30, "critical": 40}.get(x["severity"], 0) for x in findings))
    return ModuleResult(module, str(uuid4()), "rules_only" if error is None else "partial", label, None, risk,
        tuple(RuleFinding(x["rule_id"], x["severity"], x["message"], x.get("evidence", {})) for x in findings),
        explanation={"basis": "deterministic rules only; no trained-model probability is available"},
        errors=(error,) if error else (), metadata=metadata or {})


def _urls(text: str) -> list[str]:
    return list(dict.fromkeys(re.findall(r"(?i)\b(?:https?://|www\.)[^\s<>\"']+", text)))


def _text_findings(text: str, prefix: str) -> list[dict]:
    findings = []
    lowered = text.lower()
    urgency = ("urgent", "immediately", "account suspended", "act now", "within 24 hours", "final warning")
    credential = ("password", "verify your account", "login", "security code", "one-time passcode", "bank details")
    for term in urgency:
        if term in lowered:
            findings.append({"rule_id": f"{prefix}.urgency", "severity": "low", "message": "Message contains urgency language", "evidence": {"matched_phrase": term}})
            break
    for term in credential:
        if term in lowered:
            findings.append({"rule_id": f"{prefix}.credential_request", "severity": "medium", "message": "Message contains credential or account verification language", "evidence": {"matched_phrase": term}})
            break
    for url in _urls(text):
        try:
            findings.extend(analyze_url_rules(url)["findings"])
        except ValueError:
            findings.append({"rule_id": f"{prefix}.malformed_url", "severity": "medium", "message": "Message contains a malformed URL-like string", "evidence": {"value": url[:200]}})
    return findings


def analyze_email(payload: dict[str, Any]) -> ModuleResult:
    raw = payload.get("raw_email", payload.get("text", ""))
    if not isinstance(raw, str) or not raw.strip(): raise ValueError("raw_email or text is required")
    msg = Parser(policy=policy.default).parsestr(raw)
    findings = _text_findings(raw, "email")
    sender = msg.get("From")
    reply = msg.get("Reply-To")
    if sender and reply and sender.rsplit("@", 1)[-1].strip(" >") .lower() != reply.rsplit("@", 1)[-1].strip(" >").lower():
        findings.append({"rule_id": "email.reply_to_mismatch", "severity": "high", "message": "Reply-To domain differs from sender domain", "evidence": {"from": sender, "reply_to": reply}})
    checks = {name: msg.get(name) for name in ("Authentication-Results", "Received-SPF", "DKIM-Signature") if msg.get(name)}
    if not checks:
        findings.append({"rule_id": "email.auth_unavailable", "severity": "low", "message": "Email authentication results were not supplied", "evidence": {}})
    output = _result("phishing_email", "suspicious" if findings else "no_rule_match", findings, {"subject": msg.get("Subject"), "authentication_headers_supplied": sorted(checks), "urls": _urls(raw)})
    shared_predictions = []
    try:
        from ml.inference.public_module_predictor import PublicModulePredictor
        predictor = PublicModulePredictor("malicious_url")
        for url in _urls(raw):
            try: prediction = predictor.predict_url(url)
            except ValueError: continue
            if prediction["label"] == "malicious":
                findings.append({"rule_id": "email.shared_url_model", "severity": "high", "message": "A message URL was classified as malicious by the shared URL ensemble", "evidence": {"url": url[:300], "probability": prediction["probability"]}})
            shared_predictions.extend(ModelPrediction(f"shared_url:{url}:{name}", "malicious" if probability >= prediction["model_thresholds"][name] else "benign", probability) for name, probability in prediction["models"].items())
    except FileNotFoundError:
        pass
    email_prediction = None
    try:
        from ml.inference.email_predictor import PhishingEmailPredictor
        email_prediction = PhishingEmailPredictor().predict(raw)
    except FileNotFoundError:
        pass
    email_model_predictions = []
    if email_prediction:
        email_model_predictions = [ModelPrediction(name, "phishing" if probability >= email_prediction["model_thresholds"][name] else "benign", probability) for name, probability in email_prediction["models"].items()]
    combined_predictions = email_model_predictions + shared_predictions
    rule_escalates = any(item["severity"] in {"medium", "high", "critical"} for item in findings)
    label = "phishing" if rule_escalates or (email_prediction and email_prediction["label"] == "phishing") else "benign" if email_prediction else "suspicious" if findings else "unknown"
    rule_risk = min(100.0, sum({"low": 8, "medium": 18, "high": 30, "critical": 40}.get(item["severity"], 0) for item in findings))
    probability = email_prediction["probability"] if email_prediction else None
    risk_score = max(probability * 100.0 if probability is not None else 0.0, rule_risk)
    status = "analyzed" if email_prediction else "partial"
    explanation = email_prediction["explanation"] if email_prediction else {"basis": "email rules with shared URL model on extracted URLs; email classifier unavailable"}
    errors = () if email_prediction else ("email classifier unavailable; deterministic email and shared URL rules only",)
    return ModuleResult("phishing_email", output.analysis_id, status, label, probability, risk_score, tuple(RuleFinding(item["rule_id"], item["severity"], item["message"], item.get("evidence", {})) for item in findings), tuple(combined_predictions), explanation, "email-models-v1" if email_prediction else "email-rules-shared-url-v1", errors=errors, metadata={**output.metadata, "rules_escalated": rule_escalates})


def analyze_smishing(payload: dict[str, Any]) -> ModuleResult:
    text = payload.get("text", payload.get("sms", ""))
    if not isinstance(text, str) or not text.strip(): raise ValueError("text or sms is required")
    findings = _text_findings(text, "sms")
    if re.search(r"\b(?:\+?\d[\d ()-]{7,}\d)\b", text): findings.append({"rule_id": "sms.phone_number", "severity": "low", "message": "Message contains a phone-number-like string", "evidence": {}})
    result = _result("smishing", "suspicious" if findings else "no_rule_match", findings, {"urls": _urls(text)})
    try:
        from ml.inference.public_module_predictor import PublicModulePredictor
        prediction = PublicModulePredictor("smishing").predict_text(text)
        rule_escalates = any(item.severity in {"medium", "high", "critical"} for item in result.rule_findings)
        label = "smishing" if rule_escalates else prediction["label"]
        risk_score = max(prediction["probability"] * 100.0, result.risk_score or 0.0)
        return ModuleResult(result.module_id, result.analysis_id, "analyzed", label, prediction["probability"], risk_score, result.rule_findings, tuple(ModelPrediction(k, "smishing" if v >= prediction["model_thresholds"][k] else "benign", v) for k, v in prediction["models"].items()), prediction["explanation"], "sms-candidates-v1", metadata={**result.metadata, "threshold": prediction["threshold"], "rules_escalated": rule_escalates})
    except FileNotFoundError:
        return result


def analyze_qr(payload: dict[str, Any]) -> ModuleResult:
    value = payload.get("decoded_payload")
    decoded_values = []
    if isinstance(value, str) and value.strip():
        decoded_values = [value.strip()]
    elif isinstance(payload.get("path"), str):
        path = Path(payload["path"])
        if not path.is_file(): raise ValueError("QR image path does not reference a regular file")
        if path.stat().st_size > int(payload.get("max_bytes", 10 * 1024 * 1024)): raise ValueError("QR image exceeds configured size limit")
        try:
            import cv2
            image = cv2.imread(str(path), cv2.IMREAD_COLOR)
            if image is None: raise ValueError("QR input is not a supported or decodable image")
            if image.shape[0] * image.shape[1] > 20_000_000: raise ValueError("QR image dimensions exceed the pixel limit")
            detector = cv2.QRCodeDetector()
            ok, values, _, _ = detector.detectAndDecodeMulti(image)
            if ok: decoded_values = [item for item in values if item]
            if not decoded_values:
                single, _, _ = detector.detectAndDecode(image)
                if single: decoded_values = [single]
        except ImportError as exc:
            return _result("qr_phishing", "unknown", [], error="OpenCV QR decoding dependency is unavailable")
    else:
        raise ValueError("decoded_payload or QR image path is required")
    if not decoded_values:
        return _result("qr_phishing", "unknown", [{"rule_id": "qr.no_payload", "severity": "low", "message": "No decodable QR payload was found", "evidence": {}}], {"payload_type": "unknown", "url_opened": False})
    value = decoded_values[0].strip()
    findings = []
    if value.lower().startswith(("http://", "https://", "www.")):
        try: findings.extend(analyze_url_rules(value)["findings"])
        except ValueError as exc: findings.append({"rule_id": "qr.malformed_url", "severity": "high", "message": str(exc), "evidence": {}})
        kind = "url"
    elif value.upper().startswith(("UPI://", "PAYPAL://", "BITCOIN:", "ETHEREUM:")):
        kind = "payment"
        findings.append({"rule_id": "qr.payment_payload", "severity": "medium", "message": "QR payload contains a payment instruction", "evidence": {"scheme": value.split(":", 1)[0]}})
    elif value.upper().startswith("WIFI:"):
        kind = "wifi"
        findings.append({"rule_id": "qr.wifi_payload", "severity": "low", "message": "QR payload contains Wi-Fi configuration", "evidence": {}})
    elif value.upper().startswith("SMSTO:") or value.upper().startswith("TEL:"):
        kind = "communication"
        findings.append({"rule_id": "qr.communication_payload", "severity": "low", "message": "QR payload contains a phone or SMS action", "evidence": {"scheme": value.split(":", 1)[0]}})
    else: kind = "text"
    output = _result("qr_phishing", "suspicious" if findings else "no_rule_match", findings, {"payload_type": kind, "decoded_payload": value[:2000], "decoded_payloads": [item[:2000] for item in decoded_values], "multiple_codes": len(decoded_values) > 1, "url_opened": False, "visual_ml_available": False})
    if kind == "url":
        try:
            shared_url = analyze_url({"url": value})
            combined = list(output.rule_findings) + list(shared_url.rule_findings)
            return ModuleResult("qr_phishing", output.analysis_id, shared_url.status, "suspicious" if shared_url.label == "malicious" or output.label == "suspicious" else "no_rule_match", shared_url.probability, shared_url.risk_score, tuple(combined), shared_url.model_predictions, {"basis": "QR payload rules and shared malicious URL model", "url_explanation": shared_url.explanation}, "qr-shared-url-v1", errors=shared_url.errors, metadata={**output.metadata, "shared_url_analysis": True})
        except Exception as exc:
            return ModuleResult(output.module_id, output.analysis_id, "partial", output.label, None, output.risk_score, output.rule_findings, explanation={"basis": "QR payload rules; shared URL analysis unavailable"}, errors=(str(exc),), metadata=output.metadata)
    return output


def analyze_url(payload: dict[str, Any]) -> ModuleResult:
    result = analyze_url_rules(payload.get("url"))
    findings = result["findings"]
    rules_result = _result("malicious_url", "suspicious" if any(x["severity"] in {"high", "critical"} for x in findings) else "no_rule_match", findings, {"normalized_url": result["normalized_url"], "host": result["host"], "reputation": "not_checked"})
    try:
        from ml.inference.public_module_predictor import PublicModulePredictor
        prediction = PublicModulePredictor("malicious_url").predict_url(payload["url"])
        findings = list(rules_result.rule_findings)
        rule_escalates = any(item.severity in {"high", "critical"} for item in rules_result.rule_findings)
        label = "malicious" if rule_escalates else prediction["label"]
        probability = prediction["probability"]
        risk_score = max(probability * 100, rules_result.risk_score or 0.0)
        return ModuleResult("malicious_url", rules_result.analysis_id, "analyzed", label, probability, risk_score, tuple(findings), tuple(ModelPrediction(k, "malicious" if v >= prediction["model_thresholds"][k] else "benign", v) for k, v in prediction["models"].items()), prediction["explanation"], "url-candidates-v1", metadata={**rules_result.metadata, "threshold": prediction["threshold"], "url_features": prediction["features"], "rules_escalated": rule_escalates})
    except FileNotFoundError:
        return rules_result


def analyze_file(payload: dict[str, Any]) -> ModuleResult:
    path_value = payload.get("path")
    if not isinstance(path_value, str) or not path_value: raise ValueError("path is required")
    path = Path(path_value)
    if not path.is_file(): raise ValueError("file path does not reference a regular file")
    if path.stat().st_size > int(payload.get("max_bytes", 50 * 1024 * 1024)): raise ValueError("file exceeds configured size limit")
    data = path.read_bytes()
    findings = []
    suffix = path.suffix.lower()
    signatures = {".pdf": data.startswith(b"%PDF-"), ".exe": data.startswith(b"MZ"), ".dll": data.startswith(b"MZ"), ".zip": data.startswith(b"PK\x03\x04"), ".docx": data.startswith(b"PK\x03\x04"), ".xlsx": data.startswith(b"PK\x03\x04"), ".pptx": data.startswith(b"PK\x03\x04")}
    if suffix in signatures and not signatures[suffix]: findings.append({"rule_id": "file.signature_mismatch", "severity": "high", "message": "File signature does not match the extension", "evidence": {"extension": suffix}})
    entropy = 0.0
    if data:
        counts = Counter(data); entropy = -sum((count / len(data)) * math.log2(count / len(data)) for count in counts.values())
    if entropy > 7.5: findings.append({"rule_id": "file.high_entropy", "severity": "medium", "message": "File has high byte entropy", "evidence": {"entropy_bits_per_byte": round(entropy, 4)}})
    if suffix in {".docm", ".xlsm", ".pptm"} or b"vbaProject.bin" in data: findings.append({"rule_id": "file.macro_indicator", "severity": "high", "message": "Office macro indicator found", "evidence": {}})
    if suffix.lower() == ".pdf":
        for marker, rule_id, message in ((b"/JavaScript", "file.pdf_javascript", "PDF contains a JavaScript action marker"), (b"/Launch", "file.pdf_launch", "PDF contains a launch action marker"), (b"/OpenAction", "file.pdf_open_action", "PDF contains an automatic open action marker"), (b"/EmbeddedFile", "file.pdf_embedded_file", "PDF contains an embedded file marker")):
            if marker in data: findings.append({"rule_id": rule_id, "severity": "medium", "message": message, "evidence": {"marker": marker.decode("ascii")}})
    if suffix in {".exe", ".dll", ".scr", ".sys"} and data.startswith(b"MZ"):
        try:
            pe_offset = int.from_bytes(data[0x3C:0x40], "little")
            if pe_offset < 0x40 or pe_offset + 24 > len(data) or data[pe_offset:pe_offset + 4] != b"PE\0\0":
                findings.append({"rule_id": "file.invalid_pe_header", "severity": "high", "message": "PE signature is missing or outside the file bounds", "evidence": {"pe_offset": pe_offset}})
            else:
                sections = int.from_bytes(data[pe_offset + 6:pe_offset + 8], "little")
                if sections == 0 or sections > 96: findings.append({"rule_id": "file.unusual_pe_sections", "severity": "medium", "message": "PE has an unusual section count", "evidence": {"section_count": sections}})
                for marker in (b"VirtualAlloc", b"WriteProcessMemory", b"CreateRemoteThread", b"WinExec", b"URLDownloadToFile"):
                    if marker.lower() in data.lower(): findings.append({"rule_id": "file.suspicious_import_string", "severity": "medium", "message": "PE contains a suspicious API name indicator", "evidence": {"api_name": marker.decode("ascii")}})
        except (IndexError, OverflowError): findings.append({"rule_id": "file.malformed_pe", "severity": "medium", "message": "PE header could not be parsed safely", "evidence": {}})
    if suffix in {".zip", ".docx", ".xlsx", ".pptx"} and signatures.get(suffix, data.startswith(b"PK")):
        try:
            with zipfile.ZipFile(path) as archive:
                for member in archive.infolist():
                    if Path(member.filename).is_absolute() or ".." in Path(member.filename).parts: findings.append({"rule_id": "file.archive_traversal", "severity": "critical", "message": "Archive contains a path traversal entry", "evidence": {"entry": member.filename[:300]}}); break
        except zipfile.BadZipFile: findings.append({"rule_id": "file.corrupt_archive", "severity": "medium", "message": "Archive container is corrupt", "evidence": {}})
    return _result("malicious_file", "suspicious" if findings else "no_rule_match", findings, {"sha256": hashlib.sha256(data).hexdigest(), "size_bytes": len(data), "extension": suffix, "entropy_bits_per_byte": round(entropy, 4), "content_executed": False})


def analyze_call(payload: dict[str, Any]) -> ModuleResult:
    text = payload.get("transcript")
    if not isinstance(text, str) or not text.strip():
        return _result("fraud_call", "unknown", [], error="transcript is required; audio transcription and trained speech models are unavailable")
    findings = _text_findings(text, "call")
    if re.search(r"\b(?:gift cards?|crypto(?:currency)?|wire transfer|remote access|anydesk|teamviewer)\b", text, re.I): findings.append({"rule_id": "call.payment_or_remote_access", "severity": "high", "message": "Call transcript requests unusual payment or remote access", "evidence": {}})
    return _result("fraud_call", "suspicious" if findings else "no_rule_match", findings, {"transcript_analyzed": True, "audio_processed": False})


def analyze_login(payload: dict[str, Any]) -> ModuleResult:
    required = ("failed_attempts", "success_count")
    if any(key not in payload for key in required): raise ValueError("failed_attempts and success_count are required")
    failed, success = int(payload["failed_attempts"]), int(payload["success_count"])
    if failed < 0 or success < 0: raise ValueError("login counts cannot be negative")
    findings = []
    if failed >= 5: findings.append({"rule_id": "login.repeated_failures", "severity": "high" if failed >= 10 else "medium", "message": "Repeated failed login attempts detected", "evidence": {"failed_attempts": failed}})
    if payload.get("new_country"): findings.append({"rule_id": "login.new_country", "severity": "medium", "message": "Login is from a new country", "evidence": {}})
    if payload.get("new_device"): findings.append({"rule_id": "login.new_device", "severity": "low", "message": "Login is from a new device", "evidence": {}})
    if payload.get("impossible_travel"): findings.append({"rule_id": "login.impossible_travel", "severity": "critical", "message": "Login context indicates impossible travel", "evidence": {}})
    output = _result("login_attack", "suspicious" if findings else "no_rule_match", findings, {"failed_attempts": failed, "success_count": success})
    event = payload.get("event")
    if not isinstance(event, dict):
        return output
    try:
        from ml.inference.login_attack_predictor import LoginAttackPredictor
        prediction = LoginAttackPredictor().predict(event)
        label = "attack" if prediction["label"] == "attack" else "suspicious" if findings else "benign"
        model_prediction = ModelPrediction("rba-login-soft-vote-v1", prediction["label"], prediction["probability"])
        return ModuleResult("login_attack", output.analysis_id, "analyzed", label, prediction["probability"], max(output.risk_score or 0.0, prediction["probability"] * 100), output.rule_findings, (model_prediction,), prediction["explanation"], "rba-login-soft-vote-v1", metadata={**output.metadata, "models": prediction["models"], "threshold": prediction["threshold"]})
    except (FileNotFoundError, ValueError) as exc:
        return ModuleResult(output.module_id, output.analysis_id, "partial", output.label, None, output.risk_score, output.rule_findings, explanation=output.explanation, errors=(f"login model unavailable: {exc}",), metadata=output.metadata)


def analyze_deepfake(payload: dict[str, Any]) -> ModuleResult:
    media_type = payload.get("media_type")
    if media_type not in {"image", "audio", "video"}:
        raise ValueError("media_type must be image, audio, or video")
    path_value = payload.get("path")
    if not isinstance(path_value, str) or not path_value:
        raise ValueError("path is required")
    path = Path(path_value)
    if not path.is_file(): raise ValueError("file path does not reference a regular file")
    maximum = int(payload.get("max_bytes", 100 * 1024 * 1024))
    if path.stat().st_size > maximum: raise ValueError("media exceeds configured size limit")
    data = path.read_bytes()
    valid = {"image": data.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"RIFF")), "audio": data.startswith((b"RIFF", b"ID3", b"\xff\xfb", b"\xff\xf3", b"\xff\xf2")), "video": data[4:8] == b"ftyp" or data.startswith(b"RIFF")}
    findings = [] if valid[media_type] else [{"rule_id": "deepfake.signature_mismatch", "severity": "medium", "message": "Media signature does not match the declared media type", "evidence": {"media_type": media_type}}]
    return _result("deepfake", "unknown", findings, {"media_type": media_type, "size_bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "media_decoded": False}, error="no trained deepfake model is available; signature checks cannot determine manipulation")


ANALYZERS = {"phishing_email": analyze_email, "qr_phishing": analyze_qr, "malicious_url": analyze_url, "malicious_file": analyze_file, "smishing": analyze_smishing, "fraud_call": analyze_call, "login_attack": analyze_login, "deepfake": analyze_deepfake}
