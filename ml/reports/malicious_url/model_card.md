# malicious_url model card

Source: UCI PhiUSIIL Phishing URL Dataset. Candidates: xgboost_lexical, random_forest_lexical, logistic_lexical. Best single model by test F1: xgboost_lexical (F1 0.9934). This is a research dataset evaluation and does not establish production performance or future threat generalization.

Thresholds are selected on validation data. See `evaluation_report.json`, `model_comparison.csv`, and `dataset_report.md` for details.
