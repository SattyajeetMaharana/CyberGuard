# ML implementation tracker

Statuses reflect inspected or implemented evidence. `COMPLETED` means all mandatory stages passed; no module currently meets that bar.

| Module | Architecture | Dataset | Validation | Preprocess | Features | Rules | Model A | Model B | Model C | Evaluation | Calibration | Ensemble | Explainability | Inference | API | Tests | Docs |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Phishing email | IN PROGRESS | ACQUIRED | COMPLETED | COMPLETED | IN PROGRESS | IN PROGRESS | TRAINED | TRAINED | TRAINED | TESTED | TESTED | TESTED | IN PROGRESS | TESTED | NOT STARTED | TESTED | IN PROGRESS |
| QR phishing | IN PROGRESS | NEEDS DATASET | NOT STARTED | NOT STARTED | NOT STARTED | NOT STARTED | NOT STARTED | NOT STARTED | NOT STARTED | NOT STARTED | NOT STARTED | NOT STARTED | NOT STARTED | NOT STARTED | NOT STARTED | NOT STARTED | NOT STARTED |
| Malicious URL | IN PROGRESS | COMPLETED | COMPLETED | COMPLETED | COMPLETED | IN PROGRESS | TRAINED | TRAINED | TRAINED | TESTED | IN PROGRESS | TESTED | IN PROGRESS | IN PROGRESS | NOT STARTED | IN PROGRESS | IN PROGRESS |
| Malicious file | IN PROGRESS | NEEDS DATASET | NOT STARTED | NOT STARTED | IN PROGRESS | IN PROGRESS | NOT STARTED | NOT STARTED | NOT STARTED | NOT STARTED | NOT STARTED | NOT STARTED | IN PROGRESS | IN PROGRESS | NOT STARTED | IN PROGRESS | IN PROGRESS |
| Smishing | IN PROGRESS | COMPLETED | COMPLETED | COMPLETED | IN PROGRESS | IN PROGRESS | TRAINED | TRAINED | TRAINED | TESTED | TESTED | TESTED | IN PROGRESS | IN PROGRESS | NOT STARTED | IN PROGRESS | IN PROGRESS |
| Fraud call | IN PROGRESS | NEEDS DATASET | NOT STARTED | NOT STARTED | NOT STARTED | NOT STARTED | NOT STARTED | NOT STARTED | NOT STARTED | NOT STARTED | NOT STARTED | NOT STARTED | NOT STARTED | NOT STARTED | NOT STARTED | NOT STARTED | NOT STARTED |
| Login attack | IN PROGRESS | COMPLETED | COMPLETED | COMPLETED | COMPLETED | IN PROGRESS | TRAINED | TRAINED | TRAINED | TESTED | TESTED | TESTED | IN PROGRESS | TESTED | NOT STARTED | IN PROGRESS | IN PROGRESS |
| Deepfake | IN PROGRESS | NEEDS DATASET | IN PROGRESS | IN PROGRESS | IN PROGRESS | NOT STARTED | NOT STARTED | NOT STARTED | NOT STARTED | IN PROGRESS | NOT STARTED | NOT STARTED | IN PROGRESS | IN PROGRESS | NOT STARTED | IN PROGRESS | IN PROGRESS |

## Stage notes

- The existing repository has code and tests for phishing, malicious URL, account takeover, deepfake, impersonation and technical threat. Their presence is not proof that all candidate models are trained.
- QR image decoding and payload rules are implemented; malicious-file static checks, smishing model training/inference, and fraud-call transcript rules are implemented. Vision, file-model, call-model and audio models remain untrained pending dependencies/data.
- Training, evaluation and dataset status must be updated only after execution against verified data; no metric or model status is inferred from filenames.
- URL and SMS datasets now have reproducible processed splits and trained candidate artifacts. These modules are not COMPLETED: prompt-specific model architectures, complete explainability, calibration/evaluation refinements, backend APIs, and full module tests remain.
- SpamAssassin archives are safely extracted and validated; they are general ham/spam, not phishing-labeled. Recent Nazario mboxes were requested to provide phishing-positive email examples.
- CEAS_08 is validated (39,154 rows) and split by sender domain with zero overlap. Three email candidates are now trained on a deterministic balanced 3,000-row subset of the training split; untouched grouped validation/test rows produced an ensemble test F1 of 0.9880. Artifacts and reports are under `ml/models/trained/phishing/candidates` and `ml/reports/phishing_email`. This dataset is historical and metrics need external validation.
- The focused target module, URL inference, and backend URL detector suite passes: 29 tests.
- The full 31-million-row RBA CSV member was streamed without extraction. The archive checksum is recorded, balanced 10,000-row samples were prepared for each split, and user-group overlap is zero. Three candidates are trained; ensemble test F1 is 0.8489. Results are synthetic, balanced-sample research metrics only.
- EMBER is absent. The official Elastic repository documents a direct dataset URL; actionable download steps are recorded in the registry and final report.
