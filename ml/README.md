# CyberGuard ML

The ML subsystem is independently usable through a shared module contract and registry. Canonical target IDs are `phishing_email`, `qr_phishing`, `malicious_url`, `malicious_file`, `smishing`, `fraud_call`, `login_attack`, and `deepfake`.

## Current trained modules

- `malicious_url`: XGBoost, Random Forest and Logistic Regression; calibrated on validation data; domain-held-out evaluation.
- `smishing`: word/character TF-IDF Logistic Regression, Multinomial Naive Bayes and calibrated character TF-IDF SVM.
- `phishing_email`: TF-IDF word/character Logistic Regression, engineered email-feature XGBoost and calibrated character TF-IDF SVM, trained on a capped CEAS_08 training subset.
- `login_attack`: calibrated XGBoost, Random Forest and Logistic Regression models trained on balanced capped samples from the synthetic RBA corpus.

Other modules currently have deterministic analysis paths but do not have complete trained models. See [implementation tracker](../docs/ml/MASTER_IMPLEMENTATION_TRACKER.md) and [final checkpoint report](../docs/ml/FINAL_IMPLEMENTATION_REPORT.md).

## Run inference

```python
from ml.common.default_registry import build_default_registry
from ml.common.module_registry import ModuleOrchestrator

orchestrator = ModuleOrchestrator(build_default_registry())
result = orchestrator.analyze("malicious_url", {"url": "https://example.test/"})
print(result.to_dict())
```

## Prepare and train available modules

```powershell
python -m ml.training.prepare_public_datasets
python -m ml.training.train_public_text_url
python -m ml.training.prepare_rba_dataset
python -m ml.training.train_login_attack
```

Email split preparation and training are documented in `docs/ml/TRAINING_GUIDE.md`. Login analysis can include an `event` object with `timestamp`, `login_successful`, `country`, `asn`, `rtt_ms`, `device`, `browser`, and `os`; deterministic rules still accept `failed_attempts` and `success_count`.

Training scripts save candidate artifacts under `ml/models/trained/` and reports under `ml/reports/`. Dataset sources, licences, checksums and statuses are recorded in `docs/ml/DATASET_REGISTRY.md`.

## Run targeted checks

```powershell
pytest -q ml/tests/test_target_modules.py ml/tests/inference/test_malicious_url.py ml/tests/inference/test_malicious_url_detector.py
```

URL analysis is offline-only. QR image decoding uses OpenCV. The backend's existing authenticated URL endpoint adapts the new URL ensemble through its legacy predictor contract.
