# Common module contract

The canonical module IDs and serializable result types live in `ml/common/module_contract.py`. A `ModuleResult` carries an analysis ID, status, label, model probability where available, risk score, rule findings, per-model predictions, explanation, model version, errors and metadata. A rule-only result has no probability; it does not invent one.

The registry and partial-failure orchestration live in `ml/common/module_registry.py`. `ml/common/default_registry.py` registers all eight target IDs. `phishing` and `account_takeover` are legacy aliases for `phishing_email` and `login_attack`.
