"""Stable, module-neutral result contract for ML analysis."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any
from uuid import uuid4


MODULE_IDS = (
    "phishing_email",
    "qr_phishing",
    "malicious_url",
    "malicious_file",
    "smishing",
    "fraud_call",
    "login_attack",
    "deepfake",
)

LEGACY_MODULE_ALIASES = {
    "phishing": "phishing_email",
    "account_takeover": "login_attack",
}


@dataclass(frozen=True)
class RuleFinding:
    rule_id: str
    severity: str
    message: str
    evidence: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ModelPrediction:
    model_id: str
    label: str
    probability: float | None = None
    available: bool = True
    error: str | None = None


@dataclass(frozen=True)
class ModuleResult:
    module_id: str
    analysis_id: str
    status: str
    label: str
    probability: float | None
    risk_score: float | None
    rule_findings: tuple[RuleFinding, ...] = ()
    model_predictions: tuple[ModelPrediction, ...] = ()
    explanation: dict[str, Any] = field(default_factory=dict)
    model_version: str | None = None
    errors: tuple[str, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable representation."""
        return asdict(self)


def canonical_module_id(module_id: str) -> str:
    """Resolve supported legacy names to the canonical module ID."""
    if not isinstance(module_id, str) or not module_id.strip():
        raise ValueError("module_id must be a non-empty string")
    resolved = LEGACY_MODULE_ALIASES.get(module_id.strip(), module_id.strip())
    if resolved not in MODULE_IDS:
        raise ValueError(f"unsupported module_id: {module_id}")
    return resolved


def result_for_unavailable(module_id: str, error: str) -> ModuleResult:
    """Build a stable partial-failure response when a module cannot run."""
    return ModuleResult(
        module_id=canonical_module_id(module_id),
        analysis_id=str(uuid4()),
        status="unavailable",
        label="unknown",
        probability=None,
        risk_score=None,
        errors=(error,),
    )
