# CEAS_08 dataset report

The official Zenodo CSV contains 39,154 rows with binary labels. Exact text duplicates were removed before splitting; sender-domain groups are disjoint across train, validation and test. Training used a deterministic, label-stratified 3,000-row subset of the training partition to fit within local resources. Validation and test partitions were not sampled. See `ml/datasets/phishing/processed/ceas_split_report.json` for counts, checksum and group-overlap evidence.
