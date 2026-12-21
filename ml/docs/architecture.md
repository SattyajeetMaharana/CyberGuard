# Architecture

The active ML architecture is documented in [`docs/ml/MASTER_ARCHITECTURE.md`](../../docs/ml/MASTER_ARCHITECTURE.md). The common result contract is in `ml/common/module_contract.py`, module registration and orchestration are in `ml/common/module_registry.py`, and module implementations are in `ml/modules/`.

Legacy detector packages remain available while the eight target module IDs are introduced. URL analysis is a shared service for email, QR and SMS workflows. The FastAPI backend remains responsible for authenticated request handling and centralized incident/risk workflows.
