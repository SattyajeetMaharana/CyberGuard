# Training guide

1. Place verified source data under its module's `ml/datasets/<module>/raw/` folder and record provenance/licence in `docs/ml/DATASET_REGISTRY.md`.
2. Run `python -m ml.training.prepare_public_datasets` to deduplicate and build current URL and SMS splits. URL splits group by a registrable-domain heuristic; SMS exact duplicates are removed before stratification.
3. Run `python -m ml.training.train_public_text_url` to train/evaluate URL and SMS candidate families, calibrate where configured, select thresholds on validation data, and write model artifacts/reports.
4. Do not tune thresholds from test results. Reports are written to `ml/reports/<module>/` and model artifacts to `ml/models/trained/<module>/candidates/`.

## Phishing email

CEAS_08 is prepared with sender-domain grouped splits and exact-text deduplication:

```powershell
python -c "from ml.training.prepare_email_dataset import prepare_ceas_splits; print(prepare_ceas_splits())"
python -m ml.training.train_phishing_email
```

The current local configuration caps fitting to a deterministic balanced 3,000-row subset of the training split. The grouped validation and test partitions remain intact. The current candidate models are TF-IDF word/character logistic regression, engineered email features with XGBoost, and calibrated character TF-IDF linear SVM. Treat CEAS_08 results as historical research metrics.

## Login attack

RBA is supplied as a large ZIP whose CSV member expands to about 9 GB. The streaming preparation command hashes the archive in bounded blocks, reads CSV chunks directly from the ZIP member, derives simple numeric features, creates user-ID disjoint splits, and uses capped per-split/class reservoir samples:

```powershell
python -m ml.training.prepare_rba_dataset
python -m ml.training.train_login_attack
```

The dataset is fully synthetic and is not production validation. Preparation scans the full member and may take substantial time. It does not execute archive contents or write the full extracted CSV to disk.

The remaining modules still need source-specific loaders, trained candidates, full reports and module-level integration before they can be marked complete.
