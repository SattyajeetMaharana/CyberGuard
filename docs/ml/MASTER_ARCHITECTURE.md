# CyberGuard ML architecture

The existing `ml/` subsystem remains the source of truth. The target module IDs are `phishing_email`, `qr_phishing`, `malicious_url`, `malicious_file`, `smishing`, `fraud_call`, `login_attack`, and `deepfake`. Legacy `phishing` and `account_takeover` names are accepted as aliases for the first and seventh IDs; this is a routing compatibility mapping, not a claim that legacy feature sets fully satisfy the expanded specifications.

Shared module result types live in `ml/common/module_contract.py`; registration and error isolation live in `ml/common/module_registry.py`. Existing detector/risk interfaces remain available for backend compatibility. The orchestrator returns an explicit unavailable result for an individual module failure so callers can preserve successful results from other modules.

The shared URL detector should be the only URL classification implementation used by email, QR and SMS modules. Module-specific parsers and rules may extract URL evidence and delegate classification. Dataset provenance, model artifact state and model metrics must be reported separately; model training is not implied by source code or metadata.

## Current boundary

The backend security pipeline accepts detection objects and applies central risk, policy, scoring and incident behavior. ML modules should return analysis evidence to this boundary and should not reproduce the backend's identity, notification or escalation systems. New HTTP endpoints require a separate contract reconciliation before being added.
