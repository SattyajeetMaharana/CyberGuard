# CyberGuard ML implementation audit

## Scope and method

This audit records the repository state before the requested eight-module implementation. It inspects the existing `ml/` tree, shared interfaces, detector/inference/training code, dataset directories, model metadata, tests, backend pipeline and Git status. It does not claim that scripts have been executed or datasets/models trained.

## Repository state

- The ML subsystem is under `ml/`, with common contracts in `ml/common/`, detectors in `ml/detectors/`, per-category preprocessing/training/evaluation/inference/explainability folders, configuration in `ml/configs/`, datasets in `ml/datasets/`, and tests in `ml/tests/`.
- The existing categories are phishing, malicious URL, impersonation, deepfake, account takeover, and technical threat. This does not map one-to-one to the prompt's phishing email, QR phishing, malicious URL, malicious file, smishing, fraud call, login attack, and deepfake. Impersonation and technical threat are extra legacy categories; account takeover is closest to login attack.
- `ml/README.md` and `ml/docs/architecture.md` are empty. Other docs describe a detection contract, dataset policy, XAI, and model registry, but the docs do not provide a complete implementation guide.
- `ml/common/detection.py` defines a lightweight `Detection` dataclass and `Detector` protocol. `ml/common/detector_registry.py` provides category lookup and single-category dispatch. The contract does not yet include module ID, analysis/request IDs, model-level predictions, rule findings, artifacts, or partial-failure detail required by the prompt.
- The backend already has a security pipeline that consumes detection-like objects and feeds risk, policy, scoring, incident, and notification services. Any new ML API needs to preserve this boundary and reconcile its result with the backend's detection schema.
- There are existing preprocessing, training, evaluation, inference, and explanation implementations and tests for the legacy categories. Their presence alone does not establish that all candidate models are trained or that all paths work end to end.
- Dataset folders are mostly documentation and `.gitkeep` files. Some processed metadata exists for malicious URL and account takeover, but the audit found no raw dataset files in the inspected directories.
- `ml/models/metadata/` includes metadata for account-takeover, impersonation, and malicious-URL models, plus feature-importance CSVs for account takeover. A complete persisted artifact set for the prompt's 24 candidates was not found.
- `git status --short` was empty at audit time.

## Reuse and implementation gaps

Reuse the existing common detection/risk concepts, detector registry, URL feature extraction and inference, legacy data utilities, and tests where their behavior matches the new contract. Preserve legacy category APIs while introducing aliases/adapters for the new module names.

Major gaps against the prompt:

1. Four required module families (QR, file, smishing, fraud call) have no identified implementation. The other four need scope reconciliation with legacy categories.
2. There is no authoritative master module registry, complete result schema, orchestrator with partial failure/timeouts, or shared ensemble/calibration/threshold implementation visible in the inspected structure.
3. Dataset provenance, verified licensing, acquisition status, leakage checks, and module-level reports are incomplete or not centralized.
4. The required three distinct candidate families per module, actual trained artifacts, untouched-test evaluation, calibration, ensemble comparison, and model cards are not demonstrated for all modules.
5. The existing backend has a pipeline, but the eight proposed analysis endpoints and integration adapters are not established by the inspected ML contract.
6. Current tests primarily cover existing categories; they do not establish coverage of the eight target modules or all security and integration requirements.

## Architecture conflicts

The prompt explicitly requires eight target modules while existing code uses six differently named categories. Adding the four absent modules and adapters is compatible with the common-infrastructure direction. Replacing or renaming existing detectors would be breaking and is not necessary. The implementation should keep legacy modules available and add the target modules with explicit mappings (`phishing` → phishing email where applicable; `account_takeover` → login attack where applicable). This mapping must be documented because existing datasets/features may not satisfy the broader target scope.

## Dataset acquisition findings

The inspected repository does not contain the raw data files needed to validate training readiness. The PhiUSIIL processed files include 164,759 training, 35,305 validation, and 35,306 test rows with 18 engineered columns plus label; a new audit found 141,814, 28,185, and 27,987 exact duplicate rows inside these splits and thousands of exact cross-split rows. Since raw URLs are absent, URL identity leakage cannot be resolved from these features. The UCI source lists the original 54.2 MB dataset, 235,795 rows and CC BY 4.0; user download has been requested.

The UCI SMS Spam Collection is also listed CC BY 4.0 and has been requested for the smishing module. Other dataset READMEs and processed metadata do not prove source/licence verification, actual data availability, or training completion. No dataset should be marked acquired or verified without checking its source and contents.

Before training, verify suitable official/public sources and terms for each target module. Candidate dataset names in the prompt are discovery leads, not verified acquisition records. In particular, synthetic QR variants can be generated from already verified URL records, but should retain source and generation provenance. Deepfake and call datasets may require access/terms review and can be large; no manual request is issued until a source and exact required files are verified.

## Immediate implementation sequence

1. Establish the canonical eight-module IDs and backward-compatible aliases.
2. Add the shared result contract, registry, and error-isolated orchestrator around existing detector interfaces.
3. Audit each existing detector, preprocessor, training and inference path for actual behavior; preserve passing compatible behavior.
4. Create machine-readable and human-readable dataset registries, marking only evidence-backed states.
5. Implement deterministic rules and safe inference adapters for all eight modules, prioritizing reusable URL analysis and input validation.
6. Add module feature/data schemas, model/training hooks and reports without claiming training until data and execution support it.
7. Verify available local dependencies/resources and run targeted tests only when requested or needed to substantiate implementation claims.

## Limits of this audit

This audit was updated after user-provided UCI PhiUSIIL and SMS Spam Collection files were found. Both datasets were schema-checked, deduplicated and split. URL rows were grouped by a registrable-domain heuristic with zero group overlap. Three URL candidates (XGBoost, Random Forest, Logistic Regression) and three SMS candidates (word/character TF-IDF Logistic Regression, Multinomial Naive Bayes, calibrated character TF-IDF SVM) were trained and evaluated; actual reports are under `ml/reports/`. The URL prompt's CNN candidate remains absent because PyTorch is not installed; the three implemented URL candidates are distinct classical families.

This remains a partial execution audit. It does not establish production readiness, unbiased external generalization, or coverage of all required modalities. The old URL splits are superseded for training but retained in the processed folder's regenerated files only.
