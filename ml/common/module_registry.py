"""Registry and error-isolated orchestration for target ML modules."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ml.common.module_contract import (
    MODULE_IDS,
    ModuleResult,
    canonical_module_id,
    result_for_unavailable,
)


class ModuleRegistry:
    def __init__(self) -> None:
        self._modules: dict[str, Callable[[dict[str, Any]], ModuleResult]] = {}

    def register(self, module_id: str, analyzer: Callable) -> None:
        key = canonical_module_id(module_id)
        if not callable(analyzer):
            raise TypeError("analyzer must be callable")
        self._modules[key] = analyzer

    def get(self, module_id: str) -> Callable:
        key = canonical_module_id(module_id)
        try:
            return self._modules[key]
        except KeyError as exc:
            raise KeyError(f"No analyzer registered for module: {key}") from exc

    def available_modules(self) -> list[str]:
        return [module_id for module_id in MODULE_IDS if module_id in self._modules]


class ModuleOrchestrator:
    """Invoke one or more modules while preserving partial results."""

    def __init__(self, registry: ModuleRegistry):
        self.registry = registry

    def analyze(self, module_id: str, payload: dict[str, Any]) -> ModuleResult:
        if not isinstance(payload, dict):
            raise TypeError("payload must be a dictionary")
        try:
            result = self.registry.get(module_id)(payload)
            if not isinstance(result, ModuleResult):
                raise TypeError("module analyzer must return ModuleResult")
            return result
        except Exception as exc:
            # Unknown IDs are caller errors; only registered-module failures
            # become partial availability results.
            canonical_module_id(module_id)
            return result_for_unavailable(module_id, f"{type(exc).__name__}: {exc}")

    def analyze_many(self, payloads: dict[str, dict[str, Any]]) -> dict[str, ModuleResult]:
        if not isinstance(payloads, dict):
            raise TypeError("payloads must be a dictionary")
        return {
            canonical_module_id(module_id): self.analyze(module_id, payload)
            for module_id, payload in payloads.items()
        }
