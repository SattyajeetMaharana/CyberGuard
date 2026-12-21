"""Factory for the canonical registry of target modules."""

from ml.common.module_registry import ModuleRegistry
from ml.modules.analyzers import ANALYZERS


def build_default_registry() -> ModuleRegistry:
    registry = ModuleRegistry()
    for module_id, analyzer in ANALYZERS.items():
        registry.register(module_id, analyzer)
    return registry
