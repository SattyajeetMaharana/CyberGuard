# ML integration guide

`ml.common.default_registry.build_default_registry()` creates the canonical eight-module registry. `ModuleOrchestrator.analyze(module_id, payload)` returns a `ModuleResult`; `analyze_many()` isolates exceptions so one module does not prevent other requested modules from returning. Results distinguish deterministic-only outcomes (`rules_only`) from unavailable/partial paths and do not invent model probabilities.

All URL checking uses `ml.common.url_analysis.analyze_url_rules()`. It parses locally and does not make network requests. Email, QR and SMS analyzers may use these URL findings. Reputation lookup is reported as not checked.

The backend currently owns central risk, policy, incident and notification behavior. A backend adapter should map `ModuleResult` to the existing detection contract only after agreement on category, confidence, evidence, and no-model behavior. No new endpoint is claimed here.

Payload examples:

```python
{"url": "https://example.test/path"}
{"text": "Message body with a URL"}
{"raw_email": "From: sender@example.test\\nSubject: Notice\\n\\nMessage"}
{"decoded_payload": "https://example.test/"}
{"path": "path/to/file.pdf"}
{"failed_attempts": 6, "success_count": 1, "new_device": True}
{"transcript": "Call transcript text"}
{"path": "path/to/media", "media_type": "image"}
```

File and deepfake analyzers read bounded local files only. QR image decoding, media decoding, live transcription, model inference and HTTP authentication/rate limiting require further integration and dependencies.
