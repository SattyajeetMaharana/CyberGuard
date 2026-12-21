# ML testing report

Last targeted run: `pytest -q ml/tests/test_target_modules.py ml/tests/inference/test_malicious_url.py ml/tests/inference/test_malicious_url_detector.py backend/tests/test_url_detector.py` — **31 passed**.

Coverage includes all eight registry IDs, partial failures, shared URL rules, QR payload and image decode, bounded file hashing, archive traversal detection, safe tar extraction, ensemble utilities, saved URL inference and legacy detector behavior, RBA streaming preparation with user-group split checks, and trained login predictor registry inference.

Backend URL-adapter unit tests: **4 passed**. The backend analysis integration test module could not be collected because `pytest_asyncio` is not installed in the current environment. This is an environment dependency gap, not a test pass.
