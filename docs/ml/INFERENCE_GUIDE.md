# Inference guide

Build the in-process registry with `build_default_registry()` and call `ModuleOrchestrator.analyze(module_id, payload)`. URL and SMS analyzers load saved model ensembles when present and fall back to deterministic rules when artifacts are unavailable. URL payloads are never fetched. QR images can be decoded locally with OpenCV; decoded URLs reuse the shared URL model. File and media analyzers read bounded local files and do not execute them.

Example:

```python
from ml.common.default_registry import build_default_registry
from ml.common.module_registry import ModuleOrchestrator

orchestrator = ModuleOrchestrator(build_default_registry())
result = orchestrator.analyze("malicious_url", {"url": "https://example.test/path"})
print(result.to_dict())
```

An ML probability is only returned when a saved model is available. The backend's existing authenticated URL endpoint remains the API integration point for that module.
