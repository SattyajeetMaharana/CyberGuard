# Model registry

Artifacts are stored under `ml/models/trained/<module>/candidates/`. They are generated from the recorded user-provided UCI datasets and remain local/ignored where repository policy excludes large data or models.

| Module | Candidate artifacts | Calibration | Test report |
|---|---|---|---|
| malicious_url | `xgboost_lexical.joblib`, `random_forest_lexical.joblib`, `logistic_lexical.joblib`, `ensemble.joblib` | Sigmoid calibration fitted on validation data for each candidate | [evaluation report](../../ml/reports/malicious_url/evaluation_report.json) |
| smishing | `word_char_tfidf_logistic.joblib`, `word_tfidf_naive_bayes.joblib`, `char_tfidf_calibrated_svm.joblib`, `ensemble.joblib` | Calibrated SVM uses sigmoid CV on training data; ensemble threshold selected on validation data | [evaluation report](../../ml/reports/smishing/evaluation_report.json) |
| phishing_email | `tfidf_word_char_logistic.joblib`, `engineered_xgboost.joblib`, `char_tfidf_calibrated_svm.joblib`, `ensemble.joblib` | Character SVM sigmoid calibrated; ensemble threshold selected on grouped validation data | [evaluation report](../../ml/reports/phishing_email/evaluation_report.json) |
| login_attack | `xgboost_login_events.joblib`, `random_forest_login_events.joblib`, `logistic_login_events.joblib`, `ensemble.joblib` | All candidates sigmoid calibrated on grouped validation data | [evaluation report](../../ml/reports/login_attack/evaluation_report.json) |

Reported metrics are actual held-out test metrics from these runs. URL evaluation uses a domain-grouped split. SMS evaluation uses deduplicated stratified splits. Email fits a deterministic balanced 3,000-row subset of the CEAS_08 training partition; its grouped validation and test partitions remain intact. Login results use the fully synthetic RBA source and balanced capped split samples, so they are not deployment estimates. The required URL CNN, DistilBERT, and QR vision architectures are not trained in the current environment.
